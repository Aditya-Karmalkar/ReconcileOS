# Architecture

| Module | Responsibility |
|---|---|
| Next.js workspace | Intake, live run and evidence, exceptions, procurement, policy, history and analytics |
| FastAPI | Authentication, tenant context, PDF intake, typed actions and SSE replay |
| Reconcile worker | Job claims, heartbeat, retries, evidence extraction, policy evaluation and decision commit |
| Procurement and rules | Master-data import, supplier and PO matching, duplicate checks, receipt and capacity checks |
| PostgreSQL | Private documents, authoritative ledger, immutable decision snapshots and workflow events |

The database-backed job is the workflow run row. Workers claim rows using `FOR UPDATE SKIP LOCKED` in PostgreSQL and writer serialization in SQLite. A renewable 45-second lease and per-claim token guard against interrupted or stale workers. Retrying extraction is safe because financial changes occur after ownership is checked again.

For financial commit the worker locks the organization row, reloads current master, receipt, policy and allocation data, then checks all applicable rules. The same transaction records the decision, allocations, audit event and completed stage. Tenant-wide serialization prioritizes consistency over same-tenant write throughput. Unique document identity and run-line allocation constraints add database enforcement.

Invoices and extracted fields are stored as immutable document blobs plus run snapshots with provenance. Exception actions enqueue child runs and record the prior run and document. A successful rerun resolves its parent case. An unsuccessful rerun supersedes the parent case and creates an actionable follow-up, retaining both decisions.

Source documents are untrusted. The provider has no execution privileges or tools. Only deterministically supported field associations qualify for touchless processing. The audit log records app-issued mutations and the API provides authorized document downloads. Security and deployment limitations are in [deployment](docs/DEPLOYMENT.md).

