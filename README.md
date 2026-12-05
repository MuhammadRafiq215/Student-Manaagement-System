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

## Deploy the Django API

The repository includes a Render Blueprint in `render.yaml` and a self-contained backend dependency file in `backend/requirements.txt`.

1. Open [Render](https://render.com/) and sign in.
2. Choose **New → Blueprint** and connect this GitHub repository.
3. Review the proposed `northstar-api` web service and `northstar-postgres` database, then deploy the Blueprint.
4. Wait for the API health check at `/health/` to report healthy. Render assigns the service its public HTTPS URL; the expected service URL from this Blueprint is `https://northstar-api.onrender.com` if that service name is available.
5. In the Streamlit app's **Manage app → Settings → Secrets**, add the actual Render service URL:

```toml
NORTHSTAR_API_URL = "https://northstar-api.onrender.com"
```

Use the exact URL shown in the Render dashboard if Render assigns a different hostname. Do not add `/api` to the value. Save the secret and reboot the Streamlit app.

The API provides `GET /health/`, `POST /api/signup/`, `POST /api/token/`, and `GET /api/schools/`. New school registration creates the first owner account and an isolated school workspace. Signup is throttled and passwords are checked against Django's password validators.

**Deployment boundary:** the repository can prepare the service, but it cannot create a Render service or edit Streamlit Cloud secrets from GitHub. The live API URL only exists after you deploy the Blueprint in your Render account. Keep `DJANGO_SECRET_KEY` and database credentials in Render's environment settings; never commit them.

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
