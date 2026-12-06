# Streamlit application deployment

The Streamlit application is Northstar's multi-module presentation layer. The Django API is deployed separately.

## Run locally

```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
streamlit run streamlit_app.py
```

## Deploy on Streamlit Community Cloud

1. Connect this GitHub repository to Streamlit Community Cloud.
2. Select the `main` branch.
3. Set the app file path to `streamlit_app.py`.
4. Deploy using the root `requirements.txt`.
5. In the app's **Settings → Secrets**, add the public HTTPS base URL of the deployed Django API:

```toml
NORTHSTAR_API_URL = "https://your-django-api.example.com"
```

Do not include a trailing `/api` in the URL. Do not put Django credentials or secret keys in Streamlit secrets; those belong only in the Django service's environment.

The API exposes two public operational checks:
- `GET /health/` is a lightweight liveness check for the hosting platform.
- `GET /ready/` also checks the configured database and returns HTTP 503 when the database is unavailable. Streamlit uses this readiness check for its sidebar service indicator.

## Django API deployment

Deploy `backend/` as a separate Django service with a managed PostgreSQL database. Configure `DJANGO_SECRET_KEY`, `DJANGO_DEBUG=false`, `DJANGO_ALLOWED_HOSTS`, `DATABASE_URL` and (where needed) `CSRF_TRUSTED_ORIGINS`. Configure `CACHE_URL` with managed Redis before scaling to multiple application workers. Run `python manage.py migrate` from the backend directory and serve the Django application using the hosting provider's supported process configuration.

The sign-in screen calls `POST /api/token/`, then `GET /api/schools/`. It sends the selected school ID in `X-School-ID` for tenant-scoped student operations. Use HTTPS for the API. Tokens are held in Streamlit session state, not written to disk.

## What is connected today

- Django token authentication and active school membership lookup
- School selection for accounts with multiple memberships
- Student directory reads and administrator/owner student creation through the tenant-scoped API
- A fictional-data preview when no API is configured
- 18 visible product workspaces and the refreshed colour system

## Current limitations

Admissions, parent/guardian relationships, staff, classes, timetable, attendance, assessments, fees, library, transport, messaging, events, reports, HR/payroll, facilities and settings are currently interface previews. Their persistent Django models, APIs, workflows, role-specific permissions, audit trails and tests remain future milestones.

Do not enter real student, parent or staff data in the public demo. The public preview is fictional and temporary. Only the connected Django API provides authentication and school-level authorization for live student operations. Complete privacy, security, backup, monitoring and operational reviews before production use.
