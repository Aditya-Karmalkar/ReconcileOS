# Verification report

Executed locally on 14 December 2026 using fictional invoices and procurement records.

| Check | Observed result |
|---|---|
| Pytest with SQLite and local Tesseract language data | 20 passed in 33.61 s after the source-citation adapter update |
| Pytest with PostgreSQL 17 and local Tesseract language data | 20 passed in 22.81 s, including competing allocations and concurrent duplicates |
| Playwright Chromium | One end-to-end test passed in 32.7 s. It exercised real PDF upload, event history, scanned PO confirmation, cumulative block, both duplicate outcomes, correction, previous run, history search and dashboard |
| Frontend lint, TypeScript and production build | All passed |
| Docker Compose | Built both images, ran the Alembic migration and started the web, API, worker and PostgreSQL services |
| Container OCR | Extracted JUN-218 from the raster sample using the worker image's Tesseract executable |
| Production web proxy | API readiness returned ready. The authorized web proxy returned the historical approval and all 12 sample PDFs |
| Walkthrough recording | 32.12 s Chromium recording from the end-to-end run. Synthetic data and an isolated test database |

The walkthrough dashboard showed a 0.14 s median upload-to-decision time across ten completed synthetic runs. That sample included the historical seed, OCR and reviewer-triggered runs. It used the local extraction path.

The suite also asserts that an amount within the configured arithmetic tolerance cannot expand a PO's authorized value, and that a full account identifier routes to review without appearing in the run record. Provider tests check valid and invalid citations and verify two failed attempts followed by safe fallback. The live Ollama Gemma 3 1B endpoints responded, but their output did not provide valid source citations for the full fixture. The app used the verified local parser. A successful live model extraction and hosted NVIDIA NIM verification remain open. See [scenario coverage](SCENARIO_COVERAGE.md) for partial and deferred scenarios.

## Northwind invoice and Demo Lab

The original `ReconcileOS_Demo_Invoice.pdf` contains extractable text. Its invoice number and PO labels, written-out dates, formatted totals, and positioned table did not match the original parser. Its fictional supplier and PO were also absent from the original master seed. The original invoice explicitly says it has no tax registration details and its item table omits the unit of measure. Saved runs show `LOCAL_PARSER`, zero model-verified fields, and an unset `MODEL_ID` in the running backend.

The positioned layout now yields the printed invoice number, PO, date, currency, charges, item quantity and amounts with PDF evidence. CGST and SGST support a derived total when the printed tax total is omitted. Omitted charges can only be set to zero under an enabled policy and exact document arithmetic. The original remains held. The corrected fictional fixture prints the synthetic tax ID, unit and zero other charges, and the matching PO rate and posted receipt permit approval.

- Backend regression suite with OCR enabled. **28 passed**.
- Chromium. **2 passed**, covering the Demo Lab download, hold and correction, plus the five previously implemented workflows.
- The financial ledger continues to reserve net purchase-order value. The corrected invoice is ₹11,800 gross, with a ₹10,000 net reservation for 10 units.

Changes span the document parser, rule evaluation, workflow evidence, procurement import and policy API, synthetic data seed/generator, Demo Lab and investigation UI, and both test suites. The local parser supports the existing pipe layout and the verified single-item positioned layout. Unrecognized layouts and missing identity or unit evidence still require review. This follow-up did not verify a live model provider.

