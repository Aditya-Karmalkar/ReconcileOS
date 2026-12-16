# ReconcileOS — Product Requirements Document & MVP

**Version:** 1.0 | **Status:** Proposed specification | **Target:** Zamp ASA PS-1 | **Delivery window:** 7 days

## 1. Product vision
ReconcileOS is an evidence-first accounts payable workflow that turns invoice PDFs into auditable financial decisions and actionable exception cases. Its differentiator is closed-loop exception resolution: investigate, explain, request correction, receive evidence and revalidate. It does not execute payments. This is a proposed product differentiation, not a verified market-first claim.

## 2. Problem and users
AP analysts manually extract heterogeneous invoices, reconcile spreadsheets, check vendor identity, prevent duplicates and investigate discrepancies. Procurement staff resolve PO and receipt issues; finance managers own approval policies; auditors inspect decisions. Optimize for correctness, time to resolution and understandable evidence rather than agent count.

## 3. Case study contract
Based on Zamp's 2026 candidate guide, PS-1: accept realistic PDF inputs, execute an actual end-to-end workflow, produce a reasoned decision, show live execution and history, design 2–4 nontrivial edge cases, deliver a runnable link and a video of at most five minutes. Synthetic realistic invoices and PO data are permitted. No slides required for live demo. No Zamp/Pace dependency. The guide's UI guidance varies in strictness; implement a real dashboard and live run view to satisfy the stronger requirement.

## 4. Scope and success criteria
P0/P1 must work before P2/P3. All 50 scenarios below are design coverage, not a promise of implementation in one week. No mock decisions, fake progress, fabricated metrics or hardcoded fixture-specific logic. Acceptance: happy path plus four flagship scenarios pass end-to-end; every automatic approval has verified required fields, deterministic passing checks, an immutable decision record and transactional allocation. No duplicate allocation in concurrent tests. All supported fixtures have expected outcomes. Report actual measured timings and test counts; target median digital invoice processing under 30 seconds when provider is healthy, not a guarantee. Never claim real customer savings from synthetic data.

## 5. Architecture
Monorepo: `apps/web` (Next.js, TypeScript, Tailwind, shadcn/ui), `apps/api` (FastAPI, Pydantic, SQLAlchemy, Alembic), `apps/worker` (Python persisted state machine), `fixtures`, `tests`, `docs`. PostgreSQL is authoritative; private object storage or local mounted volume for documents. Docker Compose for local web/API/worker/database. PyMuPDF for text and bounding boxes; Tesseract for scanned pages; RapidFuzz for candidate matching; optional sentence-transformers for semantic matching. NVIDIA NIM via configurable OpenAI-compatible endpoint, model and key; optional local Ollama. No assumed free quota. Use SSE with persisted event IDs, reconnect and polling fallback. Use a DB-backed job queue with lease, heartbeat, bounded retries and recovery; no mandatory Redis. Deploy containerized backend with OCR installed, persistent database/storage and a reachable frontend; verify free-tier feasibility, keep local Docker fallback. Never expose secrets to browser.

## 6. Workflow and state model
1. Upload PDF or batch; validate MIME/signature, size (proposed 20 MB), page limit (50), hash and store privately. Create run and idempotency key.
2. Extract per-page text; OCR sparse/image pages; preserve page coordinates and provenance. Treat document instructions as data, never as commands.
3. Classify invoice vs unsupported document; extract structured fields with schema-constrained AI. Verify values against source spans and arithmetic; unknown fields remain null. Allow manual extraction if AI unavailable, never auto-approve unverified critical fields.
4. Resolve vendor using canonical ID/tax ID/name; fuzzy matches are suggestions. Compare bank details only against trusted master; do not change master automatically.
5. Check exact duplicate and suspected duplicate; preserve attempts and evidence.
6. Resolve PO: exact reference first; otherwise rank open same-vendor candidates using line descriptions, quantities, currency, remaining value and date. Missing/ambiguous references require human confirmation; no invented PO.
7. Reconcile line items, totals, tax, currency, cumulative quantities/value and goods receipts. Evaluate versioned policy.
8. Produce APPROVED, REVIEW_REQUIRED, ON_HOLD, or BLOCKED with rule codes, evidence, variance and next actions. Approval means eligible for downstream AP processing, not paid.
9. Create exception case, draft communication, collect correction or authorized evidence, link document revision, rerun affected checks. No automatic external email.
10. Atomically commit decision and allocations; publish persisted events; show dashboard and export decision JSON/CSV.

Execution states: QUEUED → EXTRACTING → VALIDATING → MATCHING → RECONCILING → DECIDING → COMPLETED; FAILED_RETRYABLE / FAILED_FINAL are execution failures, separate from business outcomes. Cases: OPEN → WAITING_FOR_EVIDENCE → READY_TO_REVALIDATE → RESOLVED. Each rerun has new run ID and parent link. Old decisions remain immutable; supersession is explicit. No correction may silently replace an approved allocation.

## 7. Data contracts
Invoice extraction: document type, invoice number/date/due date, vendor name/tax ID/address, bank fingerprint (masked), currency, PO references, line items (description, SKU, quantity, unit, unit price, discount, tax rate/amount, net/gross), subtotal, freight, other charges, tax total, grand total, evidence per field (page, bounding box or text span, source text, method, verification status). Monetary values are decimal strings, never floats. Missing fields null. Model confidence is not calibrated probability.
Decision: run_id, invoice_id, outcome, policy_version, rule_results[], evidence_refs[], expected/actual/variance, reason_codes[], suggested_actions[], allocation_ids[], reviewer, timestamps. Each rule result has PASS/FAIL/UNKNOWN/NOT_APPLICABLE, severity and explanation.

## 8. Financial policy and matching
Proposed demo policy: INR, approved vendors, PO-backed goods invoices, three-way match required, price variance tolerance min(1% of expected amount, INR 500), rounding tolerance INR 1, automatic approval cap INR 50,000 inclusive. These are configurable fictional company policies, not statutory rules. Amounts compared on consistent net/tax/gross bases; PO balance uses net line amounts plus separately authorized charges; gross invoice total includes tax. No cross-currency comparisons without approved FX basis. Tax checks validate supplied rates and arithmetic, not legal tax compliance.

Use Decimal with explicit currency rounding. Recalculate line net = quantity × unit price − discount; total = sum(net) + authorized charges + tax. Verify quantities and unit-of-measure; unsupported conversions require review. Match lines by SKU first, then description with human confirmation when ambiguous. Do not let total-level match conceal line mismatch. Check cumulative approved allocations against ordered quantity, received quantity and PO net value; exclude superseded/reversed allocations only through authorized reversal records. Partial invoices are valid when all limits pass. No negative amounts except explicitly supported credit-note flow. Unknown critical data never passes. Tolerance cannot override duplicate, bank-change, receipt, currency or PO capacity controls. Check exact duplicate using vendor/legal entity + normalized invoice number; file hash catches identical bytes; near duplicates require review rather than definitive fraud claims. Candidate similarity is explainable weighted score, not probability.

Decision precedence: invalid/confirmed duplicate/cancelled PO or prohibited vendor → BLOCKED; missing receipt or required evidence → ON_HOLD; ambiguous identity, suspected duplicate, price variance, bank change, unsupported currency or cap breach → REVIEW_REQUIRED; all applicable checks pass → APPROVED. Record all findings, not just first failure. Human reviewers can correct data and confirm candidates; hard financial constraints cannot be bypassed by ordinary override. Revalidate against current state inside a transaction locking affected PO lines in stable order. Unique active invoice identity and idempotent allocation constraints prevent races; retry serialization failures safely.

## 9. AI responsibilities and safeguards
Use AI for structured extraction, document classification, ambiguous description interpretation and grounded communication drafts. Use code for arithmetic, eligibility, policy, allocation and duplicate identity. AI never executes SQL, changes bank data, approves payment or sends messages. Validate output with Pydantic; reject unsupported evidence, bounded retries, redact sensitive logs. Drafts reference actual rule results only; template fallback available. Optional natural-language policy builder emits schema-validated draft, preview tests and explicit activation; never executes generated code.

## 10. Data model
- organizations, users, memberships (analyst/reviewer/admin/auditor); tenant-scoped access.
- vendors: canonical identity, tax ID, approved status, trusted masked bank fingerprint.
- purchase_orders, po_lines: currency, status, dates, ordered quantities, unit prices, authorized charges.
- goods_receipts, receipt_lines: PO line, received quantity, receipt status.
- documents: hash, storage key, MIME, revision lineage, tenant.
- invoices, invoice_lines, field_evidence: extracted/verified data and normalized identity.
- workflow_runs, workflow_events, jobs: state, timestamps, sequence, retry lease, parent run.
- decisions, rule_results, policies: immutable snapshots and versions.
- allocations: invoice/PO line, quantity, net value, active status, reversal link; unique idempotency key.
- exception_cases, case_actions, communications: owner, evidence, status, drafts, reviewer action.
- audit_events: actor, action, target, before/after metadata, time, correlation ID; append-only application permissions.
Use foreign keys, tenant-aware uniqueness, indexed normalized identifiers, status and timestamps. Migrations and seed script required. Avoid logging full bank details or document content.

## 11. API contract
`POST /v1/documents` multipart upload → document/run IDs; `POST /v1/runs` idempotent enqueue; `GET /v1/runs/{id}` snapshot; `GET /v1/runs/{id}/events` SSE with Last-Event-ID; `GET /v1/invoices` paginated/filterable; `GET /v1/invoices/{id}` evidence and decisions; `GET /v1/documents/{id}/content` authorized stream; `GET /v1/pos` and `/v1/vendors`, `/v1/receipts`; `POST /v1/master-data/import` validated CSV preview/commit; `GET /v1/cases`; `POST /v1/cases/{id}/actions` typed confirm/correct/request/revalidate; `POST /v1/cases/{id}/revisions` corrected PDF; `GET /v1/policies`, `POST /v1/policies` draft, `POST /v1/policies/{id}/activate`; `GET /v1/metrics`; `GET /v1/decisions/{id}/export`; `/health/live`, `/health/ready`. Enforce role/tenant checks, request IDs, structured errors, upload limits, rate limits and no secrets in responses. P2 endpoints only if implemented; do not expose fake routes.

## 12. UX requirements
Desktop-first responsive enterprise UI, accessible contrast, keyboard navigation, clear typography, neutral palette, compact tables, restrained semantic status colors. No generic gradient hero, glass cards, emoji icons or excessive animation. Dashboard: actual counts, status, median latency, recent runs, exceptions. Intake: drag/drop, file validation, sample fixtures explicitly labeled. Live run: persisted stage events, durations, evidence and actual errors; no artificial delays. Investigation: split PDF viewer and verified fields, candidate PO table, line-level reconciliation, rule results and decision explanation. Exception center: priority, owner, root cause, draft communication, correction upload, rerun. Procurement: vendor/PO/receipt tables and live remaining balances. Audit/history: filter, compare revisions, export. Policy: structured thresholds and version; natural language optional. Empty/loading/error states and accessible mobile fallback. Demo reset restricted to local/admin sandbox, never production data.

## 13. Scenario coverage matrix
P0 = core; P1 = flagship/important; P2 = stretch; P3 = later. Unsupported scenarios must stop safely and clearly state limitation.

| ID | Scenario | Expected handling | Priority |
|---|---|---|---|
|1|Digital PDF|Extract and verify|P0|
|2|Scanned PDF|OCR then verify|P0|
|3|Rotated scan|Orientation correction or review|P2|
|4|Poor scan|Unverified fields held|P1|
|5|Multi-page|Aggregate page evidence|P0|
|6|Different layouts|Schema extraction|P0|
|7|Missing invoice number|Hold for correction|P0|
|8|Missing date|Hold for correction|P0|
|9|Multiple invoices in PDF|Split or explicitly hold unsupported|P3|
|10|Non-invoice|Stop with reason|P0|
|11|Approved vendor|Continue|P0|
|12|Unknown vendor|Hold|P0|
|13|Prohibited vendor|Block|P0|
|14|Vendor alias|Suggest canonical identity|P1|
|15|Tax ID inconsistency|Review|P1|
|16|Bank details changed|Independent verification required|P1|
|17|Impersonation indicators|Review, not fraud verdict|P2|
|18|Exact PO|Reconcile|P0|
|19|Missing PO|Rank candidates, confirm|P1|
|20|Wrong PO|Suggest alternatives, confirm|P1|
|21|Ambiguous PO|Human selection|P1|
|22|Closed PO|Hold/block by policy|P0|
|23|Cancelled PO|Block|P0|
|24|Split invoices|Cumulative allocation|P1|
|25|Multiple POs|Explicit line allocations or hold|P3|
|26|Non-PO invoice|Separate policy or hold|P3|
|27|Exact amount|Pass if other checks pass|P0|
|28|Rounding|Configured tolerance|P0|
|29|Price variance|Review|P0|
|30|Quantity mismatch|Line-level finding|P0|
|31|Unit price mismatch|Line-level variance|P0|
|32|Tax arithmetic error|Review|P0|
|33|Discount mismatch|Review|P1|
|34|Unauthorized freight|Case and correction|P1|
|35|Foreign currency|Hold unless approved FX basis supported|P3|
|36|PO balance exceeded|Block allocation|P1|
|37|Partial delivery|Compare cumulative received quantity|P1|
|38|No receipt|Hold|P1|
|39|Credit note|Authorized reversal or hold unsupported|P3|
|40|Wrong total|Recalculate, review|P0|
|41|Identical file|Block duplicate attempt|P0|
|42|Renamed duplicate|Canonical identity check|P0|
|43|Reformatted duplicate|Normalized content comparison|P1|
|44|Altered invoice number|Near-duplicate review|P1|
|45|Suspicious amount pattern|Review with evidence|P2|
|46|Concurrent duplicate|Atomic uniqueness and locking|P0|
|47|AI unavailable|Retry or manual extraction|P0|
|48|Corrupt PDF|Actionable error|P0|
|49|Interrupted run|Lease recovery/idempotent resume|P1|
|50|Corrected invoice|Revision lineage and revalidation|P1|

## 14. MVP acceptance fixtures
Generate actual PDFs programmatically (at least three vendor layouts, one rasterized scan), realistic CSV vendor/PO/GRN master data, manifest with expected decisions. All fictional, no private data. Use isolated seed state per test.

| Fixture | Input | Expected |
|---|---|---|
| Happy | 10 units × INR 1,000, 18% tax, gross 11,800; PO and GRN 10 units | APPROVED, allocate 10 units/10,000 net |
| E1 missing PO | Raster scan, valid invoice, two candidate POs | REVIEW_REQUIRED; evidence-backed candidates; confirmation and rerun approve if valid |
| E2 cumulative | PO 100 units × 1,000; GRN 100; approved prior 75 units; incoming 30 units | BLOCKED allocation, excess 5 units/5,000 net; unchanged ledger |
| E3 disguised duplicate | Same vendor/PO/lines/amount/date, changed invoice number and layout | REVIEW_REQUIRED suspected duplicate; no allocation; exact duplicate variant BLOCKED |
| E4 freight | 10 × 1,000, unauthorized freight 500, tax 1,890, gross 12,390 | REVIEW_REQUIRED; draft correction request; revised gross 11,800 approved, original preserved |
| Additional | 10 ordered, 8 received, 10 invoiced | ON_HOLD; no allocation |
| Additional | Invalid totals, unknown vendor, changed bank, corrupt PDF, concurrent duplicate, provider outage | Safe nonapproval or explicit execution failure |

E2 decision uses hard PO capacity rule; E4 assumes freight taxable at supplied 18% for the fictional fixture. E3 similarity cannot prove fraud. Test a legitimate recurring invoice with similar amount to avoid indiscriminate blocking.

## 15. Test and reliability plan
Unit: Decimal rounding, inclusive threshold, tax, discount, missing fields, matching ties, currency mismatch, normalization, policy precedence. Integration: actual PDF extraction/OCR, DB transactions, concurrent duplicate and competing PO allocation, revision lineage, SSE reconnect, restart recovery, permissions. E2E Playwright: upload, live run, decision, candidate confirmation, corrected invoice, dashboard. Provider mocks allowed only in tests; at least one real provider smoke run when configured. Adversarial PDF text attempting prompt injection, malformed schema, oversized file, path traversal, cross-tenant access. Run pytest, frontend lint/typecheck/build, Playwright and Docker smoke. Record actual results in TEST_REPORT.md; never invent pass counts.

## 16. Security and operations
Private documents, signed/authorized access, least privilege, tenant isolation, CSRF protection if cookie auth, restrictive CORS, secret env vars, upload validation, safe subprocess timeouts, no arbitrary URL fetching, no outbound payments or email by default. Demo deployment uses synthetic data and isolated sessions or restricted credentials. Document retention/delete policy, backup/restore and audit export. Observability: structured logs, correlation IDs, latency, retries and errors. Production security/compliance certification is out of scope.

## 17. KPIs and ROI
Measured: completed runs, business outcome distribution, touchless approval rate, median/p95 processing latency, exception resolution time, exact duplicate attempts, confirmed blocked exposure (avoid double counting). Suspected duplicate amount is separate. Estimated labor value = monthly volume × touchless rate × max(0, manual minutes − automated human-touch minutes)/60 × hourly labor cost; label assumptions and exclude costs unless modeled. Never describe exposure as actual money saved.

## 18. Seven-day delivery
Day 1: confirm PS-1, map process, scaffold, schema and fixtures. Day 2: digital PDF/OCR, evidence and extraction. Day 3: deterministic reconciliation and transactional allocation. Day 4: flagship cases and correction loop. Day 5: live UI, history and review. Day 6: tests, deployment and rehearsals. Day 7: record video, submit runnable link and video. Cut P2/P3 first; prioritize working vertical slice. Free hosting/API availability unverified; Docker local fallback is not a substitute for a public runnable link if required, so arrange reachable deployment before submission.

## 19. Demo and handoff
0:00–0:25 problem and differentiation; 0:25–1:35 actual happy path; 1:35–2:20 cumulative over-invoicing; 2:20–3:35 freight correction and rerun; 3:35–4:20 duplicate or PO discovery; 4:20–4:55 history, evidence and limitations. Rehearse timings, show at least one edge case live, prepare all four for interview. No slides. Deliver README, `.env.example`, Docker Compose, migrations, fixture generator, API docs, test report, scenario coverage status, deployment instructions and video link. Never claim deployment or test success until verified.

## 20. MVP definition of done and non-goals
Working actual PDF-to-decision pipeline, OCR, vendor/PO/GRN imports, deterministic rules, safe allocation, four flagship scenarios, persisted execution, dashboard, evidence view, correction workflow, repeatable demo, tests and deployment. P2 natural-language policy, advanced embeddings and email intake only after MVP; P3 multi-PO, credit notes, FX, ERP integration and advanced document splitting deferred unless proven. No real payments, tax/legal certification, autonomous bank changes, or unrestricted external communication. Maintain explicit implemented/partial/deferred matrix. All architectural choices and thresholds above are proposed assumptions, not Zamp mandates.
