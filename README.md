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

The interface uses a refreshed multi-colour design system, responsive Streamlit layout, searchable student directory, CSV exports, attendance register preview, announcement composer, and operational charts.

## Run locally

```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
streamlit run streamlit_app.py
```

## Deployment status and hosting plan

The Streamlit front end remains on Streamlit Community Cloud. The Django API deployment is prepared as a **Render Blueprint** in the repository root (`render.yaml`), targeting the Singapore region and explicitly selecting Render's free web-service plan. Render's official documentation currently advertises a free Python web service without a credit card, but the free instance has limited resources, sleeps after 15 minutes of inactivity and can restart. If the dashboard asks for payment details, stop and do not enter them; verify that the service is still set to the Free plan.

[Render free Django hosting details](https://render.com/hosting/django) · [Render Blueprint documentation](https://render.com/docs/blueprint-spec)

The Blueprint requests the two Neon database URLs as private dashboard secrets (`sync: false`) and generates a Django secret key. It does not contain database credentials. Render supplies its own service hostname, which Django uses for allowed-host and HTTPS CSRF-origin configuration.

**Deployment workflow:** after the Blueprint is created, enter the pooled Neon URL as `DATABASE_URL` and the direct Neon URL as `DATABASE_URL_UNPOOLED` in Render's private environment settings. The free Render service does not support a separate pre-deploy command, so the included `backend/start.sh` applies migrations at process startup before starting Gunicorn. This is acceptable for the initial single-instance learning deployment; before scaling or production use, move migrations to a controlled pre-deploy/release step and use a suitable production hosting plan.

Keep the Streamlit frontend's `NORTHSTAR_API_URL` secret set to the deployed Django API base URL (no trailing `/api`). Do not commit real connection strings, database passwords or Django secret keys.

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

### Connecting the existing Neon project

1. In the existing Neon project, open **Connect** and select the `production` branch, `neondb` database and `neondb_owner` role.
2. Copy the pooled URL into the API host's secret named `DATABASE_URL`.
3. Turn connection pooling off in the Neon Connect dialog and copy the direct URL into `DATABASE_URL_UNPOOLED`.
4. The Render Blueprint generates `DJANGO_SECRET_KEY`, sets `DJANGO_DEBUG=false`, and derives allowed hosts and trusted HTTPS origins from Render's hostname.
5. The included startup script runs migrations with `DATABASE_URL_UNPOOLED`, then starts Gunicorn.
6. Configure the Streamlit app's `NORTHSTAR_API_URL` secret with the Django API's base URL (no trailing `/api`).

Do not send connection strings or passwords in chat, commit them to GitHub, or put them in Streamlit frontend source. Configure database secrets only in the private environment-variable settings of the Django API host. No Neon account, database or credential has been created as part of this code preparation.


## Honest implementation status

**Connected to Django:** authentication token sign-in, active school membership lookup, school selection, and persistent student list/create API operations. Admissions applications, guardian profiles and staff profiles have API-backed list/create flows; the remaining modules still require complete user-facing workflows.

**Backend API foundations:** admissions, guardian profiles, guardian links, academic years, classes, subjects, timetable slots, class enrolments, attendance, assessments, grade entries, staff profiles, fee invoices, fee payments, notifications and audit events have school-scoped API endpoints and model foundations. Some are API-only and do not yet have complete frontend workflows.

**Preview-only frontend modules:** library, transport, communications, events, reports, HR/payroll, facilities and some academic/finance screens still use illustrative data or session-only interactions. They are not yet production-ready workflows.

The unauthenticated preview uses fictional sample records. Do not enter real student, parent or staff information in preview mode. The workspace selector is not a substitute for server-side authorization. Only the Django API's authenticated school membership and role permissions protect live student operations.

## Technology

Python · Streamlit · Django 5.2 LTS · Django REST Framework · PostgreSQL · Pandas · Plotly · Requests
