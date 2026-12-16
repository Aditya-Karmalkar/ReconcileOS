import argparse
import os

from sqlalchemy import delete, insert, select, update
from datetime import datetime, timedelta, timezone

from fixtures.generate import generate, master_rows, samples
from reconcile.db import (allocations, audit, cases, decisions, docs, engine, events, identities, initialize,
                          policies, pos, receipts, records, runs, transaction, uid, vendors)
from reconcile.procurement import prepare_import
from reconcile.workflow import enqueue, process_one, store_pdf

def seed(db, tenant, prior=True, *, create_schema=True):
    initialize(db,tenant,create_schema=create_schema)
    with transaction(db,tenant) as s:
        already_seeded = bool(records(s,vendors,tenant))
        if already_seeded and not tenant.startswith("demo-"):
            return
        for kind, rows in master_rows().items():
            table = {"vendors":vendors,"pos":pos,"receipts":receipts}[kind]
            if already_seeded:
                field = "tax_id" if kind == "vendors" else "reference"
                existing = {row["data"][field] for row in records(s,table,tenant)}
                rows = [rows[-1]] if rows[-1][field] not in existing else []
            if rows:
                s.execute(insert(table),[{"id":uid(),"tenant":tenant,**item}
                                         for item in prepare_import(s,tenant,kind,rows)])
        if not prior or already_seeded:
            return
        current = records(s,policies,tenant,policies.c.status == "ACTIVE")[0]
        historical = uid()
        s.execute(update(policies).where(policies.c.id == current["id"]).values(status="RETIRED"))
        s.execute(insert(policies).values(id=historical,tenant=tenant,status="ACTIVE",created=current["created"],
                                          data={**current["data"],"approval_cap":"100000"}))
        name, _, _, _, document = samples(include_scan=False)[2]
        doc_id = store_pdf(s,tenant,name,document)
        reserve_until = (datetime.now(timezone.utc) + timedelta(minutes=2)).isoformat(timespec="milliseconds")
        seed_run = enqueue(s,tenant,doc_id,"demo-seed",request_key="seed:prior-75",lease=reserve_until)
    try:
        process_one(db, seed_run)
        with transaction(db,tenant) as s:
            run = records(s,runs,tenant,runs.c.request_key == "seed:prior-75")[0]
            if not records(s,decisions,tenant,decisions.c.run == run["id"],decisions.c.outcome == "APPROVED"):
                raise RuntimeError("The historical fixture did not approve.")
    finally:
        with transaction(db,tenant) as s:
            s.execute(update(policies).where(policies.c.id == historical).values(status="RETIRED"))
            s.execute(update(policies).where(policies.c.id == current["id"]).values(status="ACTIVE"))

def reset(db,tenant):
    if os.getenv("ALLOW_DEMO_RESET") != "1" or tenant != os.getenv("DEMO_TENANT") or not tenant.startswith("demo-"):
        raise SystemExit("Reset requires ALLOW_DEMO_RESET=1 and the named demo-* tenant.")
    with transaction(db,tenant) as s:
        s.execute(delete(events).where(events.c.run.in_(select(runs.c.id).where(runs.c.tenant == tenant))))
        for table in (allocations,identities,cases,decisions,runs,docs,receipts,pos,vendors,audit):
            s.execute(delete(table).where(table.c.tenant == tenant))

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--tenant",default=os.getenv("DEMO_TENANT","demo-reconcile"))
    parser.add_argument("--reset",action="store_true")
    parser.add_argument("--empty-ledger",action="store_true")
    args = parser.parse_args()
    if args.reset:
        reset(engine,args.tenant)
    generate()
    seed(engine,args.tenant,prior=not args.empty_ledger)

