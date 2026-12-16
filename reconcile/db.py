import os
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from sqlalchemy import JSON, Column, ForeignKey, Integer, LargeBinary, String, Table, UniqueConstraint, create_engine, insert, select
from sqlalchemy.orm import Session
from sqlalchemy import MetaData

def now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")

def uid():
    return uuid4().hex

metadata = MetaData()

def scoped(name, *columns, constraints=()):
    return Table(name, metadata, Column("id", String(64), primary_key=True),
                 Column("tenant", ForeignKey("organizations.id"), nullable=False, index=True),
                 *columns, *constraints)

orgs = Table("organizations", metadata, Column("id", String(64), primary_key=True))
vendors = scoped("vendors", Column("data", JSON, nullable=False))
pos = scoped("purchase_orders", Column("vendor", ForeignKey("vendors.id"), nullable=False),
             Column("data", JSON, nullable=False))
receipts = scoped("goods_receipts", Column("po", ForeignKey("purchase_orders.id"), nullable=False),
                  Column("data", JSON, nullable=False))
docs = scoped("documents", Column("name", String(500), nullable=False),
              Column("sha", String(64), nullable=False, index=True),
              Column("blob", LargeBinary, nullable=False),
              Column("previous", ForeignKey("documents.id")), Column("created", String(40), nullable=False))
runs = scoped("workflow_runs", Column("document", ForeignKey("documents.id"), nullable=False),
              Column("parent", ForeignKey("workflow_runs.id")), Column("state", String(24), nullable=False, index=True),
              Column("attempts", Integer, nullable=False, default=0), Column("lease", String(40)),
              Column("claim", String(64)), Column("created", String(40), nullable=False),
              Column("input", JSON, nullable=False), Column("extraction", JSON),
              Column("candidates", JSON), Column("error", String(300)),
              Column("request_key", String(180)), constraints=(UniqueConstraint("tenant", "request_key"),))
events = Table("workflow_events", metadata, Column("run", ForeignKey("workflow_runs.id"), primary_key=True),
               Column("seq", Integer, primary_key=True), Column("stage", String(24), nullable=False),
               Column("at", String(40), nullable=False), Column("detail", JSON, nullable=False))
policies = scoped("policies", Column("data", JSON, nullable=False), Column("status", String(12), nullable=False),
                  Column("created", String(40), nullable=False))
decisions = scoped("decisions", Column("run", ForeignKey("workflow_runs.id"), nullable=False, unique=True),
                   Column("outcome", String(24), nullable=False), Column("created", String(40), nullable=False),
                   Column("data", JSON, nullable=False))
identities = scoped("approved_identities", Column("vendor", ForeignKey("vendors.id"), nullable=False),
                    Column("number", String(200), nullable=False), Column("sha", String(64), nullable=False),
                    Column("run", ForeignKey("workflow_runs.id"), nullable=False, unique=True),
                    constraints=(UniqueConstraint("tenant", "vendor", "number"), UniqueConstraint("tenant", "sha")))
allocations = scoped("allocations", Column("run", ForeignKey("workflow_runs.id"), nullable=False),
                     Column("po", ForeignKey("purchase_orders.id"), nullable=False, index=True),
                     Column("line", String(100), nullable=False), Column("quantity", String(64), nullable=False),
                     Column("net", String(64), nullable=False),
                     constraints=(UniqueConstraint("run", "po", "line"),))
cases = scoped("exception_cases", Column("run", ForeignKey("workflow_runs.id"), unique=True, nullable=False),
               Column("status", String(30), nullable=False), Column("data", JSON, nullable=False),
               Column("created", String(40), nullable=False), Column("resolved", String(40)))
audit = scoped("audit_events", Column("actor", String(120), nullable=False),
               Column("action", String(80), nullable=False), Column("target", String(100), nullable=False),
               Column("at", String(40), nullable=False), Column("data", JSON, nullable=False))

DEFAULT_POLICY = {"currency":"INR","tolerance":"1","price_percent":"1","price_cap":"500","approval_cap":"50000"}

def make_engine(url=None):
    url = url or os.getenv("DATABASE_URL")
    if not url:
        Path("data").mkdir(exist_ok=True)
        url = "sqlite:///data/reconcile.db"
    if isinstance(url,str) and url.startswith(("postgres://","postgresql://")):
        url = "postgresql+psycopg://" + url.split("://",1)[1]
    engine = create_engine(url, pool_pre_ping=True)
    if engine.dialect.name == "sqlite":
        from sqlalchemy import event
        @event.listens_for(engine, "connect")
        def sqlite_options(connection, _):
            connection.execute("PRAGMA foreign_keys=ON")
            connection.execute("PRAGMA busy_timeout=10000")
    return engine

engine = make_engine()

@contextmanager
def transaction(db, tenant=None):
    with Session(db) as session, session.begin():
        if db.dialect.name == "sqlite":
            session.connection().exec_driver_sql("BEGIN IMMEDIATE")
        if tenant:
            session.execute(select(orgs).where(orgs.c.id == tenant).with_for_update()).one()
        yield session

def records(s, table, tenant, *where):
    return [dict(row) for row in s.execute(select(table).where(table.c.tenant == tenant, *where)).mappings()]

def record(s, table, tenant, id):
    return next(iter(records(s, table, tenant, table.c.id == id)), None)

def log(s, tenant, actor, action, target, data=None):
    s.execute(insert(audit).values(id=uid(), tenant=tenant, actor=actor, action=action,
                                   target=target, at=now(), data=data or {}))

def initialize(db, tenant, *, create_schema=True):
    if create_schema:
        metadata.create_all(db)
    with transaction(db) as s:
        if not s.execute(select(orgs).where(orgs.c.id == tenant)).first():
            s.execute(insert(orgs).values(id=tenant))
            s.execute(insert(policies).values(id=uid(), tenant=tenant, data=DEFAULT_POLICY,
                                              status="ACTIVE", created=now()))
