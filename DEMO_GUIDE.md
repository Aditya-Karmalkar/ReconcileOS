# Five-minute demo

Start the local stack, choose **Launch demo**, and open Invoice intake. Each launch starts a fresh fictional reviewer workspace. Sample documents are available in the sample panel and in `fixtures/generated`.

## Northwind invoice check

Open **Demo Lab** and select **Northwind invoice with verified identity and unit**. Inspect PO-DEMO-001 and its posted receipt, download the PDF, then choose **Run invoice**. In the resulting run, **Decision** compares the recorded outcome with the sample expectation. **Events** shows extraction and reconciliation stages.

To demonstrate a correction, start with **Northwind invoice with missing identity evidence**. The expected decision is **On Hold**. Download the verified version and upload it through **Resolution → Upload correction** on the held run. The verified invoice has ₹11,800 gross and reserves ₹10,000 of net PO value for 10 units. Use **Previous run** to return to the original decision. **Start fresh demo** opens a new isolated fictional ledger.

| Time | Workflow | What to show |
|---|---|---|
| 0:00–0:25 | Overview | What gets measured and why verification precedes allocation |
| 0:25–1:25 | `01-valid.pdf` | Live events, verified source evidence, approved decision and a 10-unit allocation |
| 1:25–2:05 | `04-cumulative-30.pdf` | Five units over capacity and INR 5,000 excess net. Procurement still shows the prior 75 units |
| 2:05–3:10 | `07-freight.pdf` and `08-corrected.pdf` | In Resolution, show the INR 500 variance and grounded draft. Use Upload correction and revisit the original from Previous run |
| 3:10–4:10 | `02-missing-po-scan.pdf` | OCR evidence, both candidate POs, weighted reasons and confirmation of PO-4201 |
| 4:10–4:55 | `05-original.pdf`, then `06-disguised.pdf` or `11-exact-duplicate.pdf` | Show the review decision or the block. Finish with audit history or the JSON export |

Use the corrected file through the original case's correction control. The sample manifest lists prerequisite submissions. For the two duplicate checks, process the original once and then upload both variants.

## Reset between rehearsals

The reset CLI requires `ALLOW_DEMO_RESET=1`, `DEMO_TENANT=demo-reconcile` and the exact tenant argument. With the local worker idle and local database selected, run `python -m fixtures.seed --tenant demo-reconcile --reset`. For Compose, stop the demo worker first and use the same command inside the API container with the opt-in environment variable. The reset is scoped to the named synthetic tenant.

A 32-second local recording was captured from the passing Chromium walkthrough. A public demonstration URL requires a reachable deployment.

