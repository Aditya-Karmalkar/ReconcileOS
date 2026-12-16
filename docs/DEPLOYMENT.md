# Deployment

## Vercel frontend

Import https://github.com/Aditya-Karmalkar/ReconcileOS in Vercel and set **Root Directory** to **apps/web**. Select the Next.js preset and Node.js 22. The committed lockfile and vercel.json configure installation and build.

Set **API_INTERNAL_URL** to your deployed API's public HTTPS origin, such as the origin assigned by your container host. This variable is read at build time. Add it to Production and any Preview environment that needs the API, then redeploy. The build fails with a specific message if this setting is absent on Vercel. Backend secrets belong on the API and worker services.

The frontend forwards /backend requests to that origin, including authenticated uploads, PDF access, guest launch and live event streams. Deploy the existing FastAPI image, persistent worker, and PostgreSQL separately on a container host. Vercel deploys the Next.js frontend in this setup. The persistent OCR worker requires its container runtime and an authoritative database.

After deployment, open a private browser window, choose Launch demo, upload a digital and scanned sample, and confirm a completed decision and PDF access. Verify the hosting proxy's upload limit with your largest intended PDF. A deployment URL is ready for the case study after these checks succeed.

## Topology

Run Alembic against PostgreSQL before starting a long-lived API and worker. Run the web service with the API origin in `API_INTERNAL_URL` at build time. A same-origin rewrite passes authenticated API, PDF and SSE traffic to FastAPI. Configure reverse proxies to stream responses and accept up to 20 MB plus multipart overhead. Use HTTPS and keep the database on a private network.

For a container host, use the Dockerfiles in `apps/api` and `apps/web`. Mount database credentials and access tokens as environment secrets. Configure the Postgres connection with TLS for remote managed services. Apply `alembic upgrade head` as a release job. Start the API with the image CMD and the persistent worker with `python -m apps.worker.main`. Verify `/health/ready`, upload a digital and a scanned fixture, and confirm the Event stream, PDF viewer and exported decision through the deployed URL.

For a fresh isolated demo workspace run `python -m fixtures.seed --tenant demo-reconcile` and set `DEMO_TENANT` to the same name. Issue an expiring-at-handoff operational credential and remove it from the environment when access ends. For a clean empty workspace after migrations, call `reconcile.db.initialize(engine, "<tenant>")` in an administrative Python process, configure `ACCESS_TOKENS`, and import the three master-data CSV formats in vendor, PO, receipt order.

Vercel can host the frontend and rewrite requests to the separate long-lived API. Verify PDF uploads at the actual configured limit and event streaming on the selected plan. Vercel documents a proxied request timeout and restricts Hobby to personal, noncommercial use. Pricing and hosted model access depend on the service account. [External rewrites](https://vercel.com/docs/routing/rewrites) · [Vercel limits](https://vercel.com/docs/limits) · [Hobby plan](https://vercel.com/docs/plans/hobby)

## Data and operations

For case-study reviewers, set a dedicated, randomly generated `DEMO_SESSION_SECRET` of at least 32 characters on the API. Share the frontend URL and tell reviewers to choose **Launch demo**. Each launch provisions a separate fictional workspace with a 12-hour reviewer session and a 40-run limit. Guest extraction uses the local PDF/OCR path. Apply ingress rate limits to `POST /v1/demo` before public exposure, and plan deletion of expired guest data according to your demo retention policy. Keep the secret unset on deployments without guest access.

- The PostgreSQL volume contains PDF blobs and decision history. Use encrypted backups and rehearse a restore into an isolated database. Monitor database growth and queue age.
- Keep API and worker service credentials scoped to the deployment. App tenant checks and the tenant transaction lock protect normal reads and writes. Identity lifecycle, row-level security and immutable external audit retention require production hardening.
- The upload endpoint checks declared type, PDF signature, page count and size. Use an ingress body limit and run the OCR worker with production CPU, memory and isolation settings.
- Configure authorization tokens in the environment rather than placing a site-wide shared secret in frontend build variables.
- Allow only approved model-provider endpoints. Enabling a remote provider sends extracted text to that provider, including supplier and invoice data.
- Set a retention policy before accepting real invoices. Demo reset is restricted to the explicitly named local demo tenant. It deletes the synthetic AP records for that tenant.
- Validate hosting access and get a public URL before the case study handoff. The documented local service binds to loopback.

