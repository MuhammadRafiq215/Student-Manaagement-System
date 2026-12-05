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


## Backend

The `backend/` directory contains a Django 5.2 LTS + Django REST Framework foundation with Django authentication, school and membership models, tenant-scoped student records, role-aware API permissions, PostgreSQL-ready settings, migrations and tests.

```bash
cd backend
pip install -r requirements.txt
# Set DJANGO_DEBUG=true and DJANGO_SECRET_KEY to a local-only secret.
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

## Honest implementation status

**Connected to Django:** authentication token sign-in, active school membership lookup, school selection, and persistent student list/create API operations.

**Preview-only modules:** admissions, guardians, staff, classes, timetable, attendance, exams, fees, library, transport, communications, events, reports, HR/payroll, facilities and settings currently provide interface structure and illustrative data. Their database models, APIs, role-specific workflows, audit trails and tests still need to be implemented before operational use.

The unauthenticated preview uses fictional sample records. Do not enter real student, parent or staff information in preview mode. The workspace selector is not a substitute for server-side authorization. Only the Django API's authenticated school membership and role permissions protect live student operations.

## Technology

Python · Streamlit · Django 5.2 LTS · Django REST Framework · PostgreSQL · Pandas · Plotly · Requests
