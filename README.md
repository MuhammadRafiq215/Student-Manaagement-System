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

The Streamlit front end remains deployed on Streamlit Community Cloud. The Django API is not yet deployed; the previous Render setup reached a payment-card verification screen, so no card details are required or stored in this repository.

We are evaluating a card-free API host separately from the database. A free PostgreSQL option such as [Neon](https://neon.com/) can provide a persistent database, but it does not host the Django web process. Neon advertises a free Postgres plan with no credit card required; free compute and storage quotas apply. Do not use a temporary SQLite file on an ephemeral web host for real school records.

[PythonAnywhere](https://www.pythonanywhere.com/) offers a limited free web app, but its published free-account limits (100 CPU seconds/day, 512 MiB disk and a one-month web-app expiry) make it a temporary learning/demo option, not a dependable school platform host. Its free accounts also have restricted outbound network access, so a connection to an external Postgres provider must be verified before choosing it.

**Current decision:** keep the Streamlit preview online, continue backend development and testing in GitHub Actions, and choose the Django host only after confirming that it supports Python/Django, outbound PostgreSQL connections, HTTPS, persistent environment variables and a free signup that does not demand a payment card. Never enter a card or share payment credentials just to continue development.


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

### When a Neon project is created later

1. In Neon, create a project and open **Connect**.
2. Copy the pooled URL into the API host's secret named `DATABASE_URL`.
3. Turn connection pooling off in the Neon Connect dialog and copy the direct URL into `DATABASE_URL_UNPOOLED`.
4. Set `DJANGO_DEBUG=false`, a long random `DJANGO_SECRET_KEY`, the API host in `DJANGO_ALLOWED_HOSTS`, and its HTTPS origin in `CSRF_TRUSTED_ORIGINS`.
5. Run `python manage.py migrate --noinput` as the host's pre-deploy command. The management entry point automatically uses `DATABASE_URL_UNPOOLED` for this command.
6. Start the API with `gunicorn --chdir backend config.wsgi:application --bind 0.0.0.0:$PORT` from the repository root.
7. Configure the Streamlit app's `NORTHSTAR_API_URL` secret with the Django API's base URL (no trailing `/api`).

Do not send connection strings or passwords in chat, commit them to GitHub, or put them in Streamlit frontend source. Configure database secrets only in the private environment-variable settings of the Django API host. No Neon account, database or credential has been created as part of this code preparation.


## Honest implementation status

**Connected to Django:** authentication token sign-in, active school membership lookup, school selection, and persistent student list/create API operations. Admissions applications, guardian profiles and staff profiles have API-backed list/create flows; the remaining modules still require complete user-facing workflows.

**Preview-only modules:** admissions, guardians, staff, classes, timetable, attendance, exams, fees, library, transport, communications, events, reports, HR/payroll, facilities and settings currently provide interface structure and illustrative data. Their database models, APIs, role-specific workflows, audit trails and tests still need to be implemented before operational use.

The unauthenticated preview uses fictional sample records. Do not enter real student, parent or staff information in preview mode. The workspace selector is not a substitute for server-side authorization. Only the Django API's authenticated school membership and role permissions protect live student operations.

## Technology

Python · Streamlit · Django 5.2 LTS · Django REST Framework · PostgreSQL · Pandas · Plotly · Requests
