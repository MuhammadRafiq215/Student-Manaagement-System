# Northstar — Multi-school Management Platform

Northstar is a multi-school management platform in development, with a **Streamlit workspace** and a **Django REST Framework backend**.

## Product workspace

The Streamlit application now has a broad school operations shell with 18 visible workspaces:

- Overview / command centre
- Admissions and applications
- Students and enrolment
- Parents and guardians
- Staff and teachers
- Classes and subjects
- Timetable and room planning
- Attendance
- Exams and gradebook
- Fees and finance
- Library
- Transport
- Communications and announcements
- Events and calendar
- Reports and analytics
- HR and payroll
- Facilities
- School settings

The interface uses a consistent multi-colour design system, a persistent Northstar masthead, a branded collapsed-sidebar canvas, grouped searchable navigation, spacious workspace layouts, operational charts and CSV exports. Connected workflows include student records, admissions, guardian and staff profiles, academic years, classes, subjects, attendance registers, fee invoices and payment receipts. Signed-in owners/administrators see the full management workspace; teachers get a teaching-focused workspace; students and guardians receive a limited portal landing page rather than the school-wide student directory.

## Run locally

```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
streamlit run streamlit_app.py
```

## Deployment architecture

Northstar uses a separate frontend and API:

- **Streamlit Community Cloud:** user-facing Streamlit application.
- **Render:** Django REST API and authentication service (Free plan for preview/development).
- **Neon PostgreSQL:** existing persistent database; retained independently of the Render service.
- **GitHub:** source control and Render Blueprint configuration.

The repository-root `render.yaml` defines the `northstar-api` Python web service. It uses `backend/` as its root directory, installs `backend/requirements.txt`, collects static files, starts the API through `backend/start.sh`, and checks `/health/`. Render generates `DJANGO_SECRET_KEY`; database URLs are private values entered during Blueprint creation.

### Render Blueprint values

- Blueprint name: `northstar` (or another unique name)
- Branch: `main`
- Blueprint path: `render.yaml`
- `DATABASE_URL`: Neon pooled connection string (hostname contains `-pooler`)
- `DATABASE_URL_UNPOOLED`: Neon direct connection string (hostname has no `-pooler`)

Use the existing Neon project's production branch, database and role. The Django runtime uses the pooled URL; `backend/manage.py` switches to the direct URL for migrations and other migration-related commands. Do not delete or replace Neon as part of the Render deployment.

### Free-tier limitations and data safety

Render Free web services spin down after 15 minutes without inbound traffic and can take about a minute to wake. Their local filesystem is ephemeral, so SQLite files and uploads stored there are not persistent. Render Free Postgres expires after 30 days; Northstar therefore retains Neon for persistent relational data. Free Render is for a fictional-data preview and development, not production school operations. Do not enter real student, guardian, staff, attendance, assessment or financial records.

After Render reports a successful deploy, verify the service's `/health/` endpoint returns HTTP 200. Only then set `NORTHSTAR_API_URL` in Streamlit Community Cloud secrets to the Render base URL (no trailing slash and no `/api`). A GitHub commit or green CI check alone does not prove the live deployment succeeded.

See [RENDER_DEPLOYMENT.md](RENDER_DEPLOYMENT.md) for the deployment checklist and [HOSTING_OPTIONS.md](HOSTING_OPTIONS.md) for the hosting decision and operational limits.

## Backend and Neon PostgreSQL

The `backend/` directory contains the Django 5.2 LTS + Django REST Framework API. It uses PostgreSQL when `DATABASE_URL` is configured and retains SQLite only as a local/CI fallback.

### Neon connection design

- `DATABASE_URL`: runtime API connection. Use Neon's **pooled** connection string (hostname includes `-pooler`).
- `DATABASE_URL_UNPOOLED`: schema migration connection. Use Neon's **direct** connection string (hostname has no `-pooler`). The Django command entry point switches to this URL for `migrate`, `showmigrations`, `sqlmigrate` and `dbshell`.
- SSL is required when `DJANGO_DEBUG=false`. Django server-side cursors are disabled when a database URL is configured because Neon pooling uses PgBouncer transaction mode.
- `psycopg[binary]` and `dj-database-url` are already included in `backend/requirements.txt`.

Neon recommends pooled connections for normal application traffic and direct connections for schema migrations and other session-dependent operations. See [Neon's connection pooling guide](https://neon.com/docs/connect/connection-pooling) and [connection guide](https://neon.com/docs/get-started/connect-neon).

### Local setup

```bash
cd backend
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
# Copy .env.example to .env and set local values.
# For local SQLite development, leave DATABASE_URL unset.
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

The safe template is in `backend/.env.example`. It contains placeholders only. Never commit a real `.env` file, connection string, database password or Django secret key.

## Honest implementation status

**Connected to Django:** authentication token sign-in, active school membership lookup, school selection, student records, admissions applications, guardian profiles, staff profiles, academic years, classes, subjects, class-subject assignments, timetable slots, attendance registers, fee invoices and fee payment receipts. The finance workspace calculates billed, received and outstanding totals from invoice/payment records, supports partial payments, and exports the invoice ledger. Fee receipt validation rejects zero/negative payments and payments above the invoice balance.

**Backend API foundations:** admissions, guardian profiles, guardian links, academic years, classes, subjects, timetable slots, class enrolments, attendance, assessments, grade entries, staff profiles, fee invoices, fee payments, notifications and audit events have school-scoped API endpoints and model foundations. Some are API-only and do not yet have complete frontend workflows.

**Preview-only frontend modules:** library, transport, communications, events, reports, HR/payroll, facilities, gradebook workflows still use illustrative data or session-only interactions. Online payment gateway checkout, automated family billing notices, guardian/student self-service account activation and detailed class-scoped teacher permissions are not yet implemented.

The unauthenticated preview uses fictional sample records. Do not enter real student, parent or staff information in preview mode. The workspace selector is not a substitute for server-side authorization. The API now applies role-based read access as well as write access: school-wide student records are not readable by student or guardian memberships. The current teacher/guardian/student portals are role-focused foundations; personal guardian/student record scoping and complete portals still need to be implemented before institutional use.

A successful Render deployment is a hosting milestone, not a production-readiness certification. Production use requires suitable hosting, tested backup/restore procedures, monitoring, controlled migrations, complete authorization and privacy controls, and an institutional security review.

## Technology

Python · Streamlit · Django 5.2 LTS · Django REST Framework · PostgreSQL · Pandas · Plotly · Requests
