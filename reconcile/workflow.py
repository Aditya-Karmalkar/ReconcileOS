import hashlib
import logging
import subprocess
from datetime import datetime, timedelta, timezone
from threading import Event, Thread

from sqlalchemy import func, insert, or_, select, update

from .db import (allocations, audit, cases, decisions, docs, events, identities,
                 log, now, policies, pos, receipts, record, records, runs, transaction, uid, vendors)
from .documents import extract
from .rules import apply_charge_defaults, evaluate, key

LOGGER = logging.getLogger("reconcile.worker")
ACTIVE = ("QUEUED","EXTRACTING","VALIDATING","MATCHING","RECONCILING","DECIDING","FAILED_RETRYABLE")
TERMINAL = ("COMPLETED","FAILED_FINAL")
MAX_ATTEMPTS = 3
LEASE_SECONDS = 45

def lease_deadline():
    return (datetime.now(timezone.utc) + timedelta(seconds=LEASE_SECONDS)).isoformat(timespec="milliseconds")

def heartbeat(db, run, stop):
    while not stop.wait(12):
        try:
            with transaction(db) as s:
                result = s.execute(update(runs).where(runs.c.id == run["id"], runs.c.claim == run["claim"])
                                   .values(lease=lease_deadline()))
                if result.rowcount != 1:
                    return
        except Exception as exc:
            LOGGER.warning("worker_heartbeat_failed run=%s error_type=%s", run["id"], type(exc).__name__)

def stage(s, run_id, state, detail=None, **updates):
    at = now()
    seq = s.scalar(select(func.max(events.c.seq)).where(events.c.run == run_id)) or 0
    previous = s.scalar(select(events.c.at).where(events.c.run == run_id, events.c.seq == seq))
    payload = dict(detail or {})
    if previous:
        payload["previous_stage_ms"] = int((datetime.fromisoformat(at)-datetime.fromisoformat(previous)).total_seconds()*1000)
    s.execute(update(runs).where(runs.c.id == run_id).values(state=state, **updates))
    s.execute(insert(events).values(run=run_id, seq=seq+1, stage=state, at=at, detail=payload))

def store_pdf(s, tenant, name, blob, previous=None):
    document = uid()
    s.execute(insert(docs).values(id=document, tenant=tenant, name=name[:500], sha=hashlib.sha256(blob).hexdigest(),
                                  blob=blob, previous=previous, created=now()))
    return document

def enqueue(s, tenant, document, actor, request_key=None, parent=None, inputs=None, lease=None):
    run = uid()
    s.execute(insert(runs).values(id=run, tenant=tenant, document=document, parent=parent, state="QUEUED",
                                  created=now(), request_key=request_key, input=inputs or {}, lease=lease))
    stage(s, run, "QUEUED")
    log(s, tenant, actor, "RUN_QUEUED", run, {"document":document,"parent":parent})
    return run

def lineage(s, tenant, run):
    related_runs = {run["id"]}
    related_docs = {run["document"]}
    parent = run["parent"]
    while parent:
        row = record(s, runs, tenant, parent)
        if not row:
            break
        related_runs.add(parent)
        related_docs.add(row["document"])
        parent = row["parent"]
    return related_runs, related_docs

def claim(db, run_id=None):
    with transaction(db) as s:
        timestamp = now()
        eligible = (or_(runs.c.lease.is_(None), runs.c.lease < timestamp) if run_id is None else
                    (runs.c.id == run_id) & (runs.c.state == "QUEUED"))
        row = s.execute(select(runs).where(runs.c.state.in_(ACTIVE), eligible)
                        .order_by(runs.c.created, runs.c.id).limit(1)
                        .with_for_update(skip_locked=True)).mappings().first()
        if not row:
            return None
        run = dict(row)
        if run["attempts"] >= MAX_ATTEMPTS:
            stage(s, run["id"], "FAILED_FINAL", {"message":"Retry limit exhausted"},
                  lease=None, claim=None, error="Retry limit exhausted")
            return None
        token = uid()
        stage(s, run["id"], "EXTRACTING", {"attempt":run["attempts"]+1},
              attempts=run["attempts"]+1, lease=lease_deadline(), claim=token, error=None)
        run.update(claim=token, attempts=run["attempts"]+1)
        return run

def owned(s, run):
    current = s.execute(select(runs.c.claim).where(runs.c.id == run["id"]).with_for_update()).scalar()
    return current == run["claim"]

def case_data(decision, invoice):
    failed = [rule for rule in decision["rules"] if rule["status"] == "FAIL"]
    main = next(rule for rule in failed if rule["severity"] == decision["outcome"])
    code = main["code"]
    party = ("Procurement" if code.startswith(("PO_", "GOODS_")) else
             "Supplier" if code in {"FREIGHT","OTHER_CHARGES","GRAND_TOTAL","LINE_TAX","VERIFIED_FIELDS"}
             else "Accounts Payable")
    facts = [f"{rule['code'].replace('_',' ').title()}: expected {rule['expected']}, actual {rule['actual']}"
             for rule in failed if rule["expected"] is not None and rule["actual"] is not None]
    body = "Please review invoice " + (invoice["number"] or "(reference unavailable)") + ".\n\n"
    body += "\n".join(facts + decision["actions"])
    return {"owner":party,"root_cause":code,"draft":body,"findings":failed,"actions":decision["actions"]}

def process_one(db, run_id=None):
    run = claim(db, run_id)
    if not run:
        return False
    tenant, identifier = run["tenant"], run["id"]
    stop = Event()
    monitor = Thread(target=heartbeat,args=(db,run,stop),daemon=True)
    monitor.start()
    try:
        with transaction(db) as s:
            document = record(s, docs, tenant, run["document"])
        invoice = extract(document["blob"], use_provider=not tenant.startswith("demo-guest-"))
        with transaction(db, tenant) as s:
            if not owned(s, run):
                return True
            stage(s, identifier, "VALIDATING", {"provider":invoice["provider"],"fields":len(invoice["evidence"]),
                                                "model_verified_fields":invoice.get("model_verified_fields",0)},
                  extraction=invoice)
        with transaction(db, tenant) as s:
            if not owned(s, run):
                return True
            stage(s, identifier, "MATCHING")
            orders = records(s, pos, tenant)
        with transaction(db, tenant) as s:
            if not owned(s, run):
                return True
            stage(s, identifier, "RECONCILING", {"purchase_orders_considered":len(orders)})
        with transaction(db, tenant) as s:
            if not owned(s, run):
                return True
            # Re-read master data and balances behind the same lock used to commit the decision.
            excluded_runs, excluded_docs = lineage(s, tenant, run)
            masters = records(s, vendors, tenant)
            orders = records(s, pos, tenant)
            receiving = records(s, receipts, tenant)
            # The tenant lock serializes all reconciliation and master-data writes.
            ledger = records(s, allocations, tenant)
            historical = records(s, decisions, tenant)
            prior = []
            for decision in historical:
                vendor = next((row for row in masters if row["id"] == decision["data"].get("vendor_id")), None)
                if decision["run"] in excluded_runs or not vendor or key(invoice["tax_id"]) != key(vendor["data"]["tax_id"]):
                    continue
                previous = record(s, runs, tenant, decision["run"])
                if previous and not {"DUPLICATE_FILE","DUPLICATE_IDENTITY"}.intersection(decision["data"]["reason_codes"]):
                    prior.append(previous)
            hashes = s.scalars(select(docs.c.id).where(docs.c.tenant == tenant, docs.c.sha == document["sha"],
                                                       docs.c.id.not_in(excluded_docs)))
            decided = {row["run"] for row in historical}
            seen_docs = set(s.scalars(select(runs.c.document).where(runs.c.tenant == tenant, runs.c.id.in_(decided))))
            duplicates = [{"id":identity} for identity in hashes if identity in seen_docs]
            policy = records(s, policies, tenant, policies.c.status == "ACTIVE")[0]
            approved_po = run["input"].get("po")
            apply_charge_defaults(invoice, policy)
            result = evaluate(invoice, masters, orders, receiving, ledger, prior, duplicates, policy, approved_po)
            for rule in result["rules"]:
                if field := rule.get("field"):
                    rule["evidence_refs"] = [field] if field in invoice["evidence"] else []
                elif rule["line"]:
                    prefixes = tuple(f"lines.{index}." for index,line in enumerate(invoice["lines"])
                                     if line["sku"] == rule["line"] or str(index+1) == rule["line"])
                    rule["evidence_refs"] = [field for field in invoice["evidence"] if field.startswith(prefixes)]
                else:
                    rule["evidence_refs"] = [field for field in invoice["evidence"] if "." not in field]
            stage(s, identifier, "DECIDING", {"policy":policy["id"],"rules":len(result["rules"])},
                  candidates=result["candidates"])
            decision_id, timestamp = uid(), now()
            entry_ids = []
            for entry in result.pop("entries"):
                entry_id = uid()
                s.execute(insert(allocations).values(id=entry_id, tenant=tenant, run=identifier, **entry))
                entry_ids.append(entry_id)
            if result["outcome"] == "APPROVED":
                s.execute(insert(identities).values(id=uid(), tenant=tenant, vendor=result["vendor_id"],
                                                     number=key(invoice["number"]), sha=document["sha"], run=identifier))
            result.update(id=decision_id, run_id=identifier, invoice_id=run["document"],
                          outcome=result["outcome"], timestamp=timestamp, policy_version=policy["id"],
                          policy=policy["data"], allocation_ids=entry_ids, reviewer=run["input"].get("reviewer"),
                          parent=run["parent"], evidence_refs=list(invoice["evidence"]))
            s.execute(insert(decisions).values(id=decision_id, tenant=tenant, run=identifier,
                                               outcome=result["outcome"], created=timestamp, data=result))
            parent_case = run["input"].get("case")
            if parent_case:
                status = "RESOLVED" if result["outcome"] == "APPROVED" else "SUPERSEDED"
                s.execute(update(cases).where(cases.c.id == parent_case, cases.c.tenant == tenant)
                          .values(status=status, resolved=timestamp if status == "RESOLVED" else None))
            if result["outcome"] != "APPROVED":
                s.execute(insert(cases).values(id=uid(), tenant=tenant, run=identifier, status="OPEN",
                                               data=case_data(result, invoice), created=timestamp))
            log(s, tenant, "worker", "DECISION_RECORDED", decision_id,
                {"outcome":result["outcome"],"run":identifier,"allocations":entry_ids})
            stage(s, identifier, "COMPLETED", {"outcome":result["outcome"]}, lease=None, claim=None, extraction=invoice)
    except Exception as exc:
        LOGGER.error("workflow_failed run=%s error_type=%s", identifier, type(exc).__name__)
        message = ("OCR could not complete. Check the OCR installation and submit a readable PDF."
                   if isinstance(exc, (FileNotFoundError, subprocess.SubprocessError)) else
                   "Processing failed. Inspect worker health and retry.")
        with transaction(db, tenant) as s:
            if owned(s, run):
                terminal = run["attempts"] >= MAX_ATTEMPTS
                retry_at = (datetime.now(timezone.utc)+timedelta(seconds=2**run["attempts"])).isoformat(timespec="milliseconds")
                stage(s, identifier, "FAILED_FINAL" if terminal else "FAILED_RETRYABLE",
                      {"message":message}, lease=None if terminal else retry_at, claim=None, error=message)
    finally:
        stop.set()
    return True

