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

## Connect Streamlit to Django

Set the following Streamlit deployment secret (or environment variable):

```toml
NORTHSTAR_API_URL = "https://your-django-api.example.com"
```

The API URL must be the public HTTPS base URL of the deployed Django service, without a trailing `/api`.

The sign-in page uses Django's `POST /api/token/` endpoint, then loads the authenticated user's active school memberships from `GET /api/schools/`. The selected school ID is sent in the `X-School-ID` header for tenant-scoped student requests.

The student directory is connected to the Django API:
- List student records for the active school
- Create a student record with an administrator/owner membership
- Search, filter and export the records shown

The token is held in Streamlit session state and is not written to a local file. Use HTTPS for the deployed API.

## Backend

The `backend/` directory contains a Django 5.2 LTS + Django REST Framework foundation with Django authentication, school and membership models, tenant-scoped student records, role-aware API permissions, PostgreSQL-ready settings, migrations and tests.

```bash
cd backend
pip install -r ../requirements.txt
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
