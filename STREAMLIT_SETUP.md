# Streamlit preview deployment

The Streamlit application is the presentation-layer preview. It is separate from the Django API backend.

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

## Backend deployment

Deploy `backend/` as a separate Django service with a managed PostgreSQL database. Configure `DJANGO_SECRET_KEY`, `DJANGO_DEBUG=false`, `DJANGO_ALLOWED_HOSTS`, `DATABASE_URL` and (where needed) `CSRF_TRUSTED_ORIGINS`. Run `python manage.py migrate` from the backend directory and serve the Django ASGI/WSGI application using the hosting provider's supported process configuration. Never commit production secrets.

## Current limitations

- The Streamlit preview still uses fictional session-state records and does not yet call the Django API.
- Workspace selection is for preview only and is not authentication or authorization.
- The backend currently provides school membership and student API foundations; admissions, attendance, assessments, fees, communication and reporting workflows remain to be built.
- Do not use real student, parent or staff data before integration, security review, backups, audit logging and privacy controls are complete.
- Removing the tracked SQLite database from the current branch does not erase copies in earlier Git commits. If it ever contained real personal data or credentials, treat the historical copy as exposed and follow GitHub's history-removal and credential-rotation procedures.
