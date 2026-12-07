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
- A fictional-data preview when no API is configured; preview records are temporary and must never be treated as school records
- 26 school workspaces, grouped by school function, with a searchable sidebar and role-filtered navigation
- Connected Django workflows for admissions, student records, guardian links, staff profiles and invitations, academic years/classes/subjects, timetable, attendance, assessments, gradebook, report cards, assignments, fees, communications and reporting
- Seven typed operational workspaces backed by relational models and the tenant-scoped `/api/institute-operations/` API: Library, Transport, HR & Payroll, Facilities, Inventory, Procurement and Visitor Management. They provide structured forms, lifecycle actions, audit history, filters and CSV exports. See [INSTITUTE_OPERATIONS.md](INSTITUTE_OPERATIONS.md) for the complete workflow map and boundaries.
- Library circulation includes renewals, overdue visibility, reservations and physical copy verification. Procurement goods receiving posts inventory ledger movements atomically. Payroll calculations are validated by the API and require independent approval; marking a run paid is not proof of bank settlement.

## Sidebar and navigation verification

The desktop sidebar uses Streamlit's native locked-open state. Sidebar navigation and account controls remain interactive, and the authenticated sign-out action is placed above the long workspace list. Narrow screens retain Streamlit's native sidebar toggle. The application does not hide Streamlit's toolbar or sidebar navigation controls with CSS. Navigation callbacks, role-specific menu boundaries, workspace search, every public workspace route and sign-out return-to-login behavior are exercised by the AppTest regression suite:

```bash
python -m unittest discover -s tests -v
```

A passing automated test verifies that the Streamlit app renders the sidebar and that each public navigation item opens its corresponding page without an app exception. It does not replace a visual check of the deployed Streamlit Community Cloud app on desktop and mobile.

## Current limitations

The public preview uses fictional, browser-session-only examples. The specialist workflows are implemented as school-scoped operational tools, but they do not replace regulated payroll/accounting systems, external payment settlement, vehicle GPS, barcode scanner hardware or visitor identity verification. Automatic email/SMS reminders and production integrations still require separate setup. A live Streamlit Community Cloud desktop/mobile smoke test and the institution's approved hosting, privacy, access-control, email, backup, monitoring and security processes remain production gates.

Do not enter real student, parent or staff data in the public demo. The public preview is fictional and temporary. Only the connected Django API provides authentication and school-level authorization for live student operations. Complete privacy, security, backup, monitoring and operational reviews before production use.
