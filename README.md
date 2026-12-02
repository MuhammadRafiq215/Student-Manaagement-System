# Northstar — School Management Platform

Northstar is a multi-school management platform in development. The repository now uses a **Streamlit presentation layer** and a **Django REST Framework backend**. The legacy Flask application and its tracked SQLite database have been removed from the current source tree.

## Product preview

The Streamlit entry point is `streamlit_app.py`. It currently provides a fictional-data preview with administrator, teacher and student workspace previews; school overview; student and faculty directories; attendance; academic performance; announcements; search; filters; charts; and CSV export.

Run the presentation layer:

```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
streamlit run streamlit_app.py
```

## Django API backend

The `backend/` directory contains a Django 5.2 LTS + Django REST Framework foundation with Django authentication/admin, school and membership models, tenant-scoped student records, role-aware API permissions, PostgreSQL-ready settings, migrations and tenant-boundary tests.

```bash
cd backend
python -m venv .venv
# Activate the environment, then install:
pip install -r ../requirements.txt
# Set DJANGO_DEBUG=true and DJANGO_SECRET_KEY to a local-only secret.
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

The API is available at `/api/`. Obtain a token from `POST /api/token/`; list your schools at `GET /api/schools/`; and access `/api/students/` with an authorized `X-School-ID` header. See [ARCHITECTURE.md](ARCHITECTURE.md) and [STREAMLIT_SETUP.md](STREAMLIT_SETUP.md).

## Important product status

The Streamlit preview still uses fictional sample records in session state and is **not yet connected to the Django API**. Its workspace selector is a preview control, not authentication. The Django API is an initial foundation, not a production-ready school system. Do not enter real student, parent or staff information until frontend integration, complete workflows, production identity, database operations, backups, audit logging, privacy controls, monitoring and security review are complete.

## Technology

Python · Streamlit · Django 5.2 LTS · Django REST Framework · PostgreSQL · Pandas · Plotly

## Author

Muhammad Rafique
