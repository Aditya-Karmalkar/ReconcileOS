import asyncio
import csv
import hmac
import io
import json
import logging
import os
import re
import secrets
import time
from collections import Counter, defaultdict, deque
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from math import ceil
from statistics import mean, median
from typing import Literal

from fastapi import Depends, FastAPI, File, Header, HTTPException, Query, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response, StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import func, insert, select, update
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from reconcile.db import (audit, cases, decisions, docs, engine, events, log, now, policies, pos, receipts,
                          record, records, runs, transaction, uid, vendors)
from reconcile.documents import MAX_SIZE, open_pdf
from reconcile.procurement import balances, parse_csv, prepare_import
from reconcile.workflow import TERMINAL, enqueue, store_pdf

LOGGER = logging.getLogger("reconcile.api")
TABLES = {"vendors":vendors,"pos":pos,"receipts":receipts}
app = FastAPI(title="ReconcileOS", version="1.0.0")
app.state.db = engine
app.add_middleware(CORSMiddleware, allow_origins=os.getenv("WEB_ORIGINS","http://localhost:3000").split(","),
                   allow_methods=["GET","POST"], allow_headers=["Authorization","Content-Type","Idempotency-Key","Last-Event-ID"])

@dataclass(frozen=True)
class Actor:
    tenant: str
    name: str
    role: str

GUEST_PREFIX = "demo-guest-"
GUEST_LIFETIME_SECONDS = 12 * 60 * 60

def guest_secret():
    secret = os.getenv("DEMO_SESSION_SECRET", "")
    return secret.encode() if len(secret) >= 32 else b""

def guest_signature(payload, secret):
    return hmac.digest(secret, payload.encode(), "sha256").hex()

def guest_actor(token):
    secret = guest_secret()
    match = re.fullmatch(r"(demo-guest-[0-9a-f]{32})\.([0-9]{1,12})\.([0-9a-f]{64})", token)
    if secret and match:
        tenant, expires, signature = match.groups()
        expected = guest_signature(f"{tenant}.{expires}", secret)
        if int(expires) > time.time() and secrets.compare_digest(signature, expected):
            return Actor(tenant, "Demo reviewer", "reviewer")
    return None

def authenticate(authorization: str | None = Header(None)):
    token = (authorization or "").removeprefix("Bearer ")
    if authorization and authorization.startswith("Bearer "):
        if actor := guest_actor(token):
            return actor
        accounts = json.loads(os.getenv("ACCESS_TOKENS", "{}"))
        for secret, profile in accounts.items():
            if secret and secrets.compare_digest(token.encode(), secret.encode()):
                tenant, name, role = profile["tenant"], profile["actor"], profile["role"]
                if role in {"analyst","reviewer","admin","auditor"}:
                    return Actor(tenant, name, role)
    raise HTTPException(401, "Enter a valid workspace access token.", headers={"WWW-Authenticate":"Bearer"})

def roles(*allowed):
    def authorize(actor: Actor = Depends(authenticate)):
        if actor.role not in allowed:
            raise HTTPException(403, "Your workspace role cannot perform this action.")
        return actor
    return authorize

write = roles("analyst","reviewer","admin")
review = roles("reviewer","admin")
admin = roles("admin")
limits = defaultdict(deque)

@app.middleware("http")
async def request_metadata(request, call_next):
    correlation = uid()
    if request.method == "POST":
        address = request.client.host if request.client else "local"
        timestamp = time.monotonic()
        if len(limits) >= 4096 and address not in limits:
            for client in list(limits):
                if not limits[client] or timestamp-limits[client][-1] >= 60:
                    del limits[client]
            if len(limits) >= 4096:
                return Response(status_code=429, headers={"Retry-After":"60","X-Request-ID":correlation})
        bucket = limits[address]
        while bucket and timestamp-bucket[0] >= 60:
            bucket.popleft()
        if len(bucket) >= 60:
            return Response(status_code=429, headers={"Retry-After":"60","X-Request-ID":correlation})
        bucket.append(timestamp)
        try:
            size = int(request.headers.get("content-length","0"))
        except ValueError:
            return Response(status_code=400, headers={"X-Request-ID":correlation})
        if size > MAX_SIZE + 65536:
            return Response(status_code=413, headers={"X-Request-ID":correlation})
    response = await call_next(request)
    response.headers["X-Request-ID"] = correlation
    response.headers["X-Content-Type-Options"] = "nosniff"
    if request.url.path.startswith("/v1/"):
        response.headers["Cache-Control"] = "private, no-store"
    route = request.scope.get("route")
    LOGGER.info("request id=%s method=%s route=%s status=%s", correlation, request.method,
                getattr(route,"path","unmatched"),response.status_code)
    return response

def database():
    return app.state.db

def require_record(s, table, actor, identity):
    item = record(s, table, actor.tenant, identity)
    if item is None:
        raise HTTPException(404, "This record could not be found.")
    return item

@app.get("/health/live")
def live():
    return {"status":"ok"}

@app.get("/health/ready")
def ready():
    try:
        with Session(database()) as s:
            s.execute(select(runs.c.id).limit(1))
    except Exception:
        raise HTTPException(503, "Database or migrations unavailable.") from None
    return {"status":"ready"}

@app.get("/v1/session")
def session_info(actor: Actor = Depends(authenticate)):
    return {"tenant":actor.tenant,"actor":actor.name,"role":actor.role}

@app.get("/v1/demo")
def demo_status():
    return {"available":bool(guest_secret())}

@app.post("/v1/demo", status_code=201)
def start_demo():
    secret = guest_secret()
    if not secret:
        raise HTTPException(404,"Guest demo access is disabled.")
    from fixtures.seed import seed
    tenant = GUEST_PREFIX + uid()
    seed(database(),tenant,create_schema=False)
    expires = int(time.time()) + GUEST_LIFETIME_SECONDS
    payload = f"{tenant}.{expires}"
    return {"token":f"{payload}.{guest_signature(payload,secret)}"}

def check_guest_capacity(s, actor):
    if actor.tenant.startswith(GUEST_PREFIX):
        count = s.scalar(select(func.count()).select_from(runs).where(runs.c.tenant == actor.tenant))
        if count >= 40:
            raise HTTPException(429,"This demo has reached its run limit. Start a new demo to continue.")

def read_pdf(file):
    if file.content_type not in {"application/pdf","application/octet-stream"}:
        raise HTTPException(415, "Choose a PDF file.")
    blob = file.file.read(MAX_SIZE + 1)
    try:
        with open_pdf(blob):
            pass
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    name = Path((file.filename or "invoice.pdf").replace("\\","/")).name
    return name, blob

@app.post("/v1/documents", status_code=202)
def upload(file: UploadFile = File(...), idempotency_key: str | None = Header(None,max_length=140),
           actor: Actor = Depends(write)):
    name, blob = read_pdf(file)
    with transaction(database(), actor.tenant) as s:
        if idempotency_key:
            prior = records(s, runs, actor.tenant, runs.c.request_key == actor.name + ":" + idempotency_key)
            if prior:
                import hashlib
                document = require_record(s, docs, actor, prior[0]["document"])
                if document["sha"] != hashlib.sha256(blob).hexdigest():
                    raise HTTPException(409, "The idempotency key was already used for a different PDF.")
                return {"document_id":document["id"],"run_id":prior[0]["id"]}
        check_guest_capacity(s, actor)
        document = store_pdf(s, actor.tenant, name, blob)
        run = enqueue(s, actor.tenant, document, actor.name,
                      actor.name + ":" + idempotency_key if idempotency_key else None)
        return {"document_id":document,"run_id":run}

class RetryRun(BaseModel):
    run_id: str

@app.post("/v1/runs", status_code=202)
def retry(body: RetryRun, actor: Actor = Depends(review)):
    with transaction(database(), actor.tenant) as s:
        run = require_record(s, runs, actor, body.run_id)
        if run["state"] != "FAILED_FINAL":
            raise HTTPException(409, "Only terminal execution failures can be retried here.")
        key = "retry:" + run["id"]
        prior = records(s, runs, actor.tenant, runs.c.request_key == key)
        if not prior:
            check_guest_capacity(s, actor)
        return {"run_id":prior[0]["id"] if prior else enqueue(s, actor.tenant, run["document"],
                                                               actor.name, key, run["id"], run["input"])}

def snapshot(s, actor, run_id):
    run = require_record(s, runs, actor, run_id)
    doc = s.execute(select(docs.c.id, docs.c.name, docs.c.previous, docs.c.created)
                    .where(docs.c.id == run["document"], docs.c.tenant == actor.tenant)).mappings().one()
    decision = next(iter(records(s, decisions, actor.tenant, decisions.c.run == run_id)), None)
    case = next(iter(records(s, cases, actor.tenant, cases.c.run == run_id)), None)
    history = [dict(row) for row in s.execute(select(events).where(events.c.run == run_id)
                                            .order_by(events.c.seq)).mappings()]
    public = {k:v for k,v in run.items() if k not in {"claim","request_key","lease"}}
    return {**public,"file":dict(doc),"decision":decision["data"] if decision else None,"case":case,"events":history}

@app.get("/v1/runs/{run_id}")
@app.get("/v1/invoices/{run_id}")
def get_run(run_id: str, actor: Actor = Depends(authenticate)):
    with Session(database()) as s:
        return snapshot(s, actor, run_id)

@app.get("/v1/runs/{run_id}/events")
async def run_events(run_id: str, last_event_id: int = Header(0, ge=0), after: int = Query(0,ge=0),
                     actor: Actor = Depends(authenticate)):
    def batch(cursor):
        with Session(database()) as s:
            item = require_record(s, runs, actor, run_id)
            rows = list(s.execute(select(events).where(events.c.run == run_id, events.c.seq > cursor)
                                  .order_by(events.c.seq)).mappings())
            return item["state"], rows

    initial = await run_in_threadpool(batch, max(last_event_id, after))

    async def stream():
        cursor = max(last_event_id, after)
        state, rows = initial
        deadline = time.monotonic()+25
        while True:
            for row in rows:
                cursor = row["seq"]
                yield f"id: {cursor}\ndata: {json.dumps(dict(row))}\n\n"
            if state in TERMINAL or time.monotonic() >= deadline:
                return
            if not rows:
                yield ": keepalive\n\n"
            await asyncio.sleep(.65)
            state, rows = await run_in_threadpool(batch, cursor)

    return StreamingResponse(stream(),media_type="text/event-stream",headers={"X-Accel-Buffering":"no"})

@app.get("/v1/documents/{document_id}/content")
def document_content(document_id: str, actor: Actor = Depends(authenticate)):
    with Session(database()) as s:
        item = require_record(s, docs, actor, document_id)
        return Response(item["blob"], media_type="application/pdf", headers={"Content-Disposition":"inline"})

@app.get("/v1/invoices")
def invoices(q: str = Query("",max_length=100), outcome: str = "", offset: int = Query(0,ge=0),
             sort: Literal["latest","earliest"] = "latest",
             limit: int = Query(50,ge=1,le=100), actor: Actor = Depends(authenticate)):
    with Session(database()) as s:
        found = s.execute(
            select(runs.c.id,runs.c.state,runs.c.created,runs.c.extraction,docs.c.name,decisions.c.outcome)
            .join(docs,runs.c.document == docs.c.id).outerjoin(decisions,decisions.c.run == runs.c.id)
            .where(runs.c.tenant == actor.tenant).order_by(
                runs.c.created.desc() if sort == "latest" else runs.c.created.asc(), runs.c.id)).mappings()
        rows = []
        for row in found:
            extraction = row["extraction"] or {}
            searchable = " ".join((row["name"],extraction.get("number") or "",extraction.get("vendor") or ""))
            if (not outcome or row["outcome"] == outcome) and q.casefold() in searchable.casefold():
                rows.append({k:v for k,v in row.items() if k != "extraction"} |
                            {"number":extraction.get("number"),"vendor":extraction.get("vendor"),
                             "gross":extraction.get("gross"),"currency":extraction.get("currency")})
        return {"items":rows[offset:offset+limit],"total":len(rows)}

@app.get("/v1/cases")
def case_list(actor: Actor = Depends(authenticate)):
    with Session(database()) as s:
        return sorted(records(s,cases,actor.tenant),key=lambda row:row["created"],reverse=True)

class CaseAction(BaseModel):
    action: Literal["confirm_po","revalidate","request_evidence"]
    po: str | None = None

def case_run(s, actor, case_id):
    case = require_record(s,cases,actor,case_id)
    run = require_record(s,runs,actor,case["run"])
    if case["status"] in {"READY_TO_REVALIDATE","RESOLVED","SUPERSEDED"}:
        raise HTTPException(409, "This case already has a pending or successful revalidation.")
    if records(s, decisions, actor.tenant, decisions.c.run == run["id"], decisions.c.outcome == "APPROVED"):
        raise HTTPException(409, "An approved allocation requires an authorized reversal.")
    return case, run

def fork_case(s, actor, case, run, document, po, action):
    check_guest_capacity(s, actor)
    next_id = enqueue(s,actor.tenant,document,actor.name,parent=run["id"],
                      inputs={"reviewer":actor.name,"case":case["id"],"po":po})
    s.execute(update(cases).where(cases.c.id == case["id"]).values(status="READY_TO_REVALIDATE"))
    log(s,actor.tenant,actor.name,action,case["id"],{"new_run":next_id,"po":po})
    return {"run_id":next_id}

@app.post("/v1/cases/{case_id}/actions", status_code=202)
def case_action(case_id: str, body: CaseAction, actor: Actor = Depends(review)):
    with transaction(database(),actor.tenant) as s:
        case, run = case_run(s,actor,case_id)
        if body.action == "request_evidence":
            s.execute(update(cases).where(cases.c.id == case_id).values(status="WAITING_FOR_EVIDENCE"))
            log(s,actor.tenant,actor.name,"EVIDENCE_REQUEST_PREPARED",case_id)
            return {"status":"WAITING_FOR_EVIDENCE"}
        po = run["input"].get("po")
        if body.action == "confirm_po":
            if not body.po or body.po not in {row["id"] for row in run["candidates"] or []}:
                raise HTTPException(422, "Choose a listed purchase order candidate.")
            po = body.po
        return fork_case(s,actor,case,run,run["document"],po,body.action.upper())

@app.post("/v1/cases/{case_id}/revisions", status_code=202)
def revision(case_id: str, file: UploadFile = File(...), actor: Actor = Depends(review)):
    name, blob = read_pdf(file)
    with transaction(database(),actor.tenant) as s:
        case, run = case_run(s,actor,case_id)
        document = store_pdf(s,actor.tenant,name,blob,previous=run["document"])
        return fork_case(s,actor,case,run,document,None,"CORRECTED_DOCUMENT")

@app.get("/v1/vendors")
def vendor_list(actor: Actor = Depends(authenticate)):
    with Session(database()) as s:
        return records(s,vendors,actor.tenant)

@app.get("/v1/pos")
def order_list(actor: Actor = Depends(authenticate)):
    with Session(database()) as s:
        return balances(s,actor.tenant)

@app.get("/v1/receipts")
def receipt_list(actor: Actor = Depends(authenticate)):
    with Session(database()) as s:
        return records(s,receipts,actor.tenant)

class ImportRequest(BaseModel):
    kind: Literal["vendors","pos","receipts"]
    csv: str = Field(max_length=400000)
    commit: bool = False

@app.post("/v1/master-data/import")
def master_import(body: ImportRequest, actor: Actor = Depends(admin)):
    try:
        rows, errors = parse_csv(body.kind,body.csv)
        if errors:
            return {"rows":rows,"errors":errors,"committed":0}
        with transaction(database(),actor.tenant) as s:
            prepared = prepare_import(s,actor.tenant,body.kind,rows)
            if body.commit:
                s.execute(insert(TABLES[body.kind]),[{"id":uid(),"tenant":actor.tenant,**row} for row in prepared])
                log(s,actor.tenant,actor.name,"MASTER_IMPORTED",body.kind,{"count":len(prepared)})
            return {"rows":rows,"errors":[],"committed":len(prepared) if body.commit else 0}
    except ValueError as exc:
        raise HTTPException(422,str(exc)) from exc

@app.get("/v1/policies")
def policy_list(actor: Actor = Depends(authenticate)):
    with Session(database()) as s:
        return sorted(records(s,policies,actor.tenant),key=lambda row:row["created"],reverse=True)

class PolicyDraft(BaseModel):
    currency: Literal["INR"] = "INR"
    allow_omitted_zero_charges: bool = False
    tolerance: Decimal = Field(ge=0,le=10,max_digits=6,decimal_places=2)
    price_percent: Decimal = Field(ge=0,le=10,max_digits=6,decimal_places=2)
    price_cap: Decimal = Field(ge=0,le=10000,max_digits=10,decimal_places=2)
    approval_cap: Decimal = Field(gt=0,le=10000000,max_digits=12,decimal_places=2)

@app.post("/v1/policies", status_code=201)
def policy_draft(body: PolicyDraft, actor: Actor = Depends(admin)):
    with transaction(database(),actor.tenant) as s:
        identity = uid()
        s.execute(insert(policies).values(id=identity,tenant=actor.tenant,data=body.model_dump(mode="json"),
                                          status="DRAFT",created=now()))
        log(s,actor.tenant,actor.name,"POLICY_DRAFT_CREATED",identity)
        return {"id":identity}

@app.post("/v1/policies/{policy_id}/activate")
def activate(policy_id: str, actor: Actor = Depends(admin)):
    with transaction(database(),actor.tenant) as s:
        policy = require_record(s,policies,actor,policy_id)
        if policy["status"] != "DRAFT":
            raise HTTPException(409,"Only a draft can be activated.")
        s.execute(update(policies).where(policies.c.tenant == actor.tenant,policies.c.status == "ACTIVE")
                  .values(status="RETIRED"))
        s.execute(update(policies).where(policies.c.id == policy_id).values(status="ACTIVE"))
        log(s,actor.tenant,actor.name,"POLICY_ACTIVATED",policy_id,policy["data"])
        return {"id":policy_id}

@app.get("/v1/audit")
def audit_list(actor: Actor = Depends(authenticate)):
    with Session(database()) as s:
        return [dict(row) for row in s.execute(select(audit).where(audit.c.tenant == actor.tenant)
                                              .order_by(audit.c.at.desc()).limit(100)).mappings()]

@app.get("/v1/decisions/{decision_id}/export")
def decision_export(decision_id: str, format: Literal["json","csv"] = "json",
                    actor: Actor = Depends(authenticate)):
    with Session(database()) as s:
        item = require_record(s,decisions,actor,decision_id)
        if format == "csv":
            stream = io.StringIO()
            columns = ("decision","run","outcome","policy","code","status","line","expected","actual","variance","action")
            writer = csv.DictWriter(stream,fieldnames=columns)
            writer.writeheader()
            for rule in item["data"]["rules"]:
                row = {"decision":decision_id,"run":item["run"],"outcome":item["outcome"],
                       "policy":item["data"]["policy_version"],**{key:rule[key] for key in columns[4:]}}
                writer.writerow({key:("'" + value if value and value.lstrip().startswith(("=","+","-","@")) else value)
                                 for key,value in row.items()})
            return Response(stream.getvalue(),media_type="text/csv",
                            headers={"Content-Disposition":f'attachment; filename="decision-{decision_id}.csv"'})
        return Response(json.dumps(item["data"],indent=2),media_type="application/json",
                        headers={"Content-Disposition":f'attachment; filename="decision-{decision_id}.json"'})

@app.get("/v1/metrics")
def metrics(actor: Actor = Depends(authenticate)):
    with Session(database()) as s:
        ds = records(s,decisions,actor.tenant)
        workflow = {row["id"]:row for row in records(s,runs,actor.tenant)}
        cs = records(s,cases,actor.tenant)
    outcomes = Counter(row["outcome"] for row in ds)
    reason_counts = Counter(code for row in ds for code in row["data"]["reason_codes"])
    latencies = [(datetime.fromisoformat(row["created"])-datetime.fromisoformat(workflow[row["run"]]["created"]))
                 .total_seconds()*1000 for row in ds]
    latencies.sort()
    resolved = [(datetime.fromisoformat(row["resolved"])-datetime.fromisoformat(row["created"])).total_seconds()
                for row in cs if row["resolved"]]
    exposure = Decimal(0)
    seen = set()
    touchless = 0
    duplicate_attempts = 0
    for item in ds:
        run = workflow[item["run"]]
        ext = run["extraction"] or {}
        reasons = set(item["data"]["reason_codes"])
        duplicate = bool(reasons & {"DUPLICATE_FILE","DUPLICATE_IDENTITY"})
        duplicate_attempts += int(duplicate)
        touchless += int(item["outcome"] == "APPROVED" and not run["parent"])
        identity = (item["data"]["vendor_id"],ext.get("number"))
        if (item["outcome"] == "BLOCKED" and not duplicate and all(identity)
            and identity not in seen and ext.get("currency") == "INR" and ext.get("gross")):
            seen.add(identity)
            exposure += max(Decimal(0),Decimal(ext["gross"]))
    trend = Counter(row["created"][:10] for row in ds if row["outcome"] != "APPROVED")
    reviewed = sum(bool(row["data"]["reviewer"]) or row["outcome"] == "REVIEW_REQUIRED" for row in ds)
    return {"completed":len(ds),"runs":len(workflow),"outcomes":outcomes,"reason_counts":reason_counts,
            "touchless_rate":touchless/len(ds) if ds else 0,
            "median_ms":median(latencies) if latencies else None,"average_ms":mean(latencies) if latencies else None,
            "p95_ms":latencies[ceil(len(latencies)*.95)-1] if latencies else None,
            "review_rate":reviewed/len(ds) if ds else 0,
            "open_cases":sum(row["status"] not in {"RESOLVED","SUPERSEDED"} for row in cs),
            "median_resolution_seconds":median(resolved) if resolved else None,
            "duplicate_attempts":duplicate_attempts,"blocked_exposure":str(exposure),
            "exception_trend":dict(sorted(trend.items()))}

@app.get("/v1/samples")
def sample_list(actor: Actor = Depends(authenticate)):
    directory = Path(os.getenv("DEMO_FIXTURES_DIR","fixtures/generated"))
    if os.getenv("DEMO_TENANT") != actor.tenant and not actor.tenant.startswith(GUEST_PREFIX):
        return []
    manifest = directory / "manifest.json"
    return json.loads(manifest.read_text(encoding="utf-8")) if manifest.exists() else []

@app.get("/v1/samples/{name}")
def sample(name: str, actor: Actor = Depends(authenticate)):
    if name not in {sample["file"] for sample in sample_list(actor)}:
        raise HTTPException(404,"Sample unavailable.")
    return FileResponse(Path(os.getenv("DEMO_FIXTURES_DIR","fixtures/generated")) / name,
                        media_type="application/pdf",filename=name)

