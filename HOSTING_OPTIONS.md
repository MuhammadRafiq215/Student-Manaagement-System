# Northstar hosting and deployment decision

Reviewed 6 December 2026 after Render account verification became available.

## Current architecture

- **Frontend:** Streamlit Community Cloud.
- **API and identity:** Django 5.2 + Django REST Framework on Render Free (preview/development deployment).
- **Persistent database:** the existing Neon PostgreSQL project.
- **Source and deployment configuration:** GitHub `main` branch and the root `render.yaml` Blueprint.

Render is now the selected API deployment target. The repository already contains a Render Blueprint for the Django API; no replacement host or database migration is required to begin deployment.

## Why Neon remains

Keep the existing Neon database. Render is hosting the Django web process; it does not need to own the database.

- Render Free web services have an ephemeral filesystem. Local SQLite files and uploaded files are not durable across restarts, redeploys, or spin-downs.
- Render documents that Free Postgres databases expire 30 days after creation.
- The existing Neon PostgreSQL database is already integrated into Django and provides persistence independently of the Render service lifecycle.

Do not delete, recreate, reset, or migrate the existing Neon project as part of this deployment. Use its existing production branch and credentials. Take a verified backup before any future schema/data migration.

## Render Free limitations

Render Free is appropriate for a development deployment and a fictional-data demonstration, not a production school information system.

- A free web service spins down after 15 minutes without inbound traffic. The next request can take about a minute while it wakes.
- Free web services have an ephemeral filesystem and no persistent disk.
- Free services can restart at any time.
- The workspace receives 750 free instance hours per calendar month; usage is shared across free services in that workspace.
- Free services have resource, bandwidth and build-minute limits. Review current usage and pricing in the Render dashboard.
- Do not store real student, guardian, staff, attendance, assessment or financial data in this free deployment.

Official details: https://render.com/docs/free

## Blueprint configuration

The repository-root `render.yaml` defines:

- Service: `northstar-api`
- Runtime: Python
- Plan: Free
- Region: Singapore
- Root directory: `backend`
- Build: install `backend/requirements.txt` and collect static files
- Start: `backend/start.sh` (runs migrations, then Gunicorn)
- Health check: `/health/`
- Generated secret: `DJANGO_SECRET_KEY`
- Private environment variables: `DATABASE_URL` and `DATABASE_URL_UNPOOLED`

When Render asks for Blueprint values:

1. Set a unique Blueprint name, for example `northstar`.
2. Select branch `main` and Blueprint path `render.yaml`.
3. For `DATABASE_URL`, use the existing Neon **pooled** connection string (hostname contains `-pooler`).
4. For `DATABASE_URL_UNPOOLED`, use the existing Neon **direct** connection string (hostname has no `-pooler`).
5. Leave generated `DJANGO_SECRET_KEY` generation enabled. Do not supply or commit a secret in source control.
6. Keep the service on the Free plan for the preview deployment.

Neon recommends pooled connections for normal application traffic and direct connections for schema migrations and session-dependent operations. Django's `manage.py` switches to `DATABASE_URL_UNPOOLED` for migration-related commands.

Neon connection guide: https://neon.com/docs/connect/connection-pooling

## Deployment sequence

1. Review the Blueprint configuration and confirm the selected branch is `main`.
2. Add both Neon connection strings in Render's private environment-variable prompt. Never paste them into GitHub, source files, screenshots, or chat.
3. Deploy the Blueprint.
4. Wait for the Render build and deploy to finish. Inspect build/runtime logs for migration or database errors.
5. Open `https://<your-render-service>.onrender.com/health/` and verify an HTTP 200 response containing `{"status":"ok","service":"northstar-api"}`.
6. Only after the API health check succeeds, add `NORTHSTAR_API_URL` to Streamlit Community Cloud secrets, using the Render base URL without a trailing slash or `/api`.
7. Verify sign-in and school membership using fictional test accounts and records. Do not use real student data in this free preview.

The Blueprint uses `autoDeployTrigger: checksPass`; automatic deploys depend on configured GitHub checks passing. A successful GitHub commit is not proof that Render deployed successfully.

## Operational safety

- Keep all connection strings, passwords, API tokens and Django secrets in private provider settings.
- Do not commit `.env`, Streamlit secrets, database dumps or real school records.
- Do not use SQLite or local uploads for deployed persistent data.
- Do not run destructive migrations or reset the Neon database to troubleshoot deployment.
- The current startup script applies migrations at service startup because Render Free does not provide a separate pre-deploy command. This is acceptable for a single-instance preview, but production should use a controlled migration/release process.
- Keep the Streamlit preview clearly labelled as fictional data until authentication, tenant isolation, role permissions and all required workflows have been independently verified.

## Production readiness

A successful free deployment proves that the service can build, start and connect to its database. It does **not** make Northstar production-ready for real schools. Before any real student information is used, Northstar needs a suitable production hosting plan, tested backups and restore procedures, monitoring, controlled migrations, complete tenant and personal-record authorization, privacy controls, and an institutional security review.
