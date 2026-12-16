# ReconcileOS

ReconcileOS turns supplier invoice PDFs into evidence-backed accounts payable decisions. It verifies the supplier, reconciles invoice lines against purchase orders and posted receipts, and creates a resolution case when an invoice needs attention. Reviewers can confirm a PO or submit a corrected PDF, then see the resulting decision alongside the original.

## Run the demo

Docker Compose runs the Next.js web app, FastAPI API, worker and PostgreSQL. The worker image includes Tesseract OCR.

For Vercel, import this repository with **Root Directory = apps/web** and set **API_INTERNAL_URL** to the deployed API's HTTPS origin. The API, OCR worker and PostgreSQL run on a separate container host. Follow the [Vercel deployment instructions](docs/DEPLOYMENT.md).

On Windows, run this from the repository root.

```powershell
./docs/compose-demo.ps1
```

Open [ReconcileOS](http://127.0.0.1:3000) and choose **Launch demo**. Each guest gets a fresh fictional workspace for 12 hours, with invoice upload and reviewer actions. The script saves the admin token in `data/compose-access-token.txt` for existing workspace administration. The API exposes [interactive documentation](http://127.0.0.1:8000/docs) and [readiness](http://127.0.0.1:8000/health/ready).

For other shells, copy `.env.example` to `.env`. Replace the example database password in both entries and generate an unguessable token for the `ACCESS_TOKENS` JSON map. Start the stack with `docker compose up --build -d --wait`. Keep the initial database password for later starts against the same volume. Compose binds the web and API to loopback.

### Local Windows fallback

```powershell
python -m venv .venv
.venv/Scripts/python.exe -m pip install -r apps/api/requirements-test.txt
npm --prefix apps/web ci
./docs/local.ps1
```

Use `data/local-access-token.txt` to sign in. Install Tesseract and put it on PATH, set `TESSERACT_BIN` to its executable path, or place the official English trained data in `data/tessdata/eng.traineddata` for PyMuPDF's built-in Tesseract. [Tesseract installation](https://tesseract-ocr.github.io/tessdoc/Installation.html) · [English trained data](https://github.com/tesseract-ocr/tessdata_fast/blob/main/eng.traineddata)

The local script starts API, worker and web processes and stores their PIDs in `data/local-processes.json`. For manual starts use `python -m fixtures.seed`, `python -m uvicorn apps.api.main:app`, `python -m apps.worker.main`, and `npm --prefix apps/web run dev` from separate terminals with matching environment settings.

## Processing architecture

```mermaid
flowchart LR
    UI[Next.js workspace] <--> API[FastAPI]
    API <--> DB[(PostgreSQL or local SQLite)]
    Worker[Database-backed worker] <--> DB
    Worker --> OCR[PyMuPDF and Tesseract]
    Worker --> AI[Optional OpenAI-compatible model]
    Worker --> Rules[Decimal reconciliation]
    Rules --> DB
    API -->|SSE replay| UI
```

The worker stores event IDs, stage timestamps, evidence and decisions. Under a database lock it checks receipt quantities and cumulative PO utilization, then commits the decision and approved allocations together. Reviewer actions create child runs. Approved means eligible for downstream accounts payable processing.

PO discovery ranks eligible vendor orders by SKU overlap, description, currency, remaining quantity and value, and order date. A reviewer confirms missing or unmatched references. Communication drafts use the recorded rule findings. See [architecture](ARCHITECTURE.md) and [decisions](DECISIONS.md).

## Synthetic fixtures

`python -m fixtures.generate` recreates the PDFs, CSV master files and outcome manifest in `fixtures/generated`. The demo seed records a 75-unit historical approval under a temporary INR 100,000 cap and restores the standard INR 50,000 policy. See the [demo guide](DEMO_GUIDE.md) for the full acceptance sequence and restricted reset command.

## Models and access

Set `MODEL_ID`, `MODEL_BASE_URL` and `MODEL_API_KEY` in the API/worker environment. NVIDIA NIM uses `https://integrate.api.nvidia.com/v1`. Ollama uses its own configured base URL and installed model. Set `MODEL_STRUCTURED_RESPONSE=1` for endpoints that accept the JSON-schema response format. The optional request timeout defaults to 15 seconds and can be raised up to 90 seconds for local cold starts. Keep the model key on the backend. [NVIDIA NIM LLM API reference](https://docs.api.nvidia.com/nim/reference/llm-apis) · [Ollama OpenAI compatibility](https://docs.ollama.com/api/openai-compatibility)

The provider extracts structured fields. Pydantic and source-span verification check the response. The supported-layout parser independently checks field semantics before automatic approval. Unknown layouts can surface provider evidence and enter review. A configured provider gets two attempts, followed by the evidence-backed local fallback.

The MVP uses environment-provisioned bearer tokens for analyst, reviewer, admin and auditor roles. Use an isolated token for each participant. Documents are stored as private database blobs behind tenant authorization. See [deployment](docs/DEPLOYMENT.md) for database backups, operational limits and access setup.

## APIs and verification

| API | Use |
|---|---|
| `POST /v1/documents` | Multipart upload with optional idempotency key |
| `GET /v1/runs/{id}` and `GET /v1/runs/{id}/events` | Run snapshot and SSE replay via `Last-Event-ID` |
| `GET /v1/invoices` and `GET /v1/documents/{id}/content` | Search and private PDF access |
| `GET /v1/cases` and `POST /v1/cases/{id}/actions` | List exceptions, confirm PO, prepare evidence request or revalidate |
| `POST /v1/cases/{id}/revisions` | Upload a corrected PDF |
| `POST /v1/master-data/import` | Validate CSV or commit a validated import |
| `GET /v1/audit`, `GET /v1/metrics`, `GET /v1/policies` | Audit, measured KPIs and versioned policies |
| `GET /v1/decisions/{id}/export` | Download the JSON decision record |

Run `python -m pytest -q`, then `npm run lint`, `npm run typecheck`, `npm run build` and `npm run test:e2e` in `apps/web`. Playwright needs Chromium, OCR, and a configured Python interpreter. See [test report](TEST_REPORT.md) and [scenario coverage](SCENARIO_COVERAGE.md) for executed checks and limits.

Current coverage focuses on one INR goods invoice per PDF and one PO per invoice. Unsupported cases hold or route to review. Manual data entry, active bank-change verification workflows, approved allocation reversals, document retention controls and external publication are tracked in the deployment and coverage documents.

