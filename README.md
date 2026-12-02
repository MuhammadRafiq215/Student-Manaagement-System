# Northstar — School Management Platform

A modern, role-aware school management experience built as a Streamlit showcase, with the original Flask application retained in the repository.

## Streamlit showcase

The Streamlit entry point is `streamlit_app.py`. It currently includes:
- **Administrator workspace:** school overview, student directory, faculty, attendance, academics and announcements
- **Teacher workspace:** class performance, attendance, student directory and announcements
- **Student workspace:** personal overview, academic progress, attendance and school updates
- Search and grade/status filters for the student directory
- Interactive performance charts, CSV export and a session-only add-student flow
- Responsive dashboard styling and fictional sample records

### Run locally

```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
streamlit run streamlit_app.py
```

See [STREAMLIT_SETUP.md](STREAMLIT_SETUP.md) for deployment steps and important limitations.

## Important: demo, not production

This is a portfolio/demo build. The role selector is a visual preview, **not secure authentication or authorization**. Sample student data is fictional and changes are held only in the current Streamlit session. Do not enter real student or staff information. Production use requires secure authentication, server-side permissions, persistent storage, audit logs, backups and privacy controls.

## Original Flask application

The existing Flask codebase remains available. Its original entry point is:

```bash
python run.py
```

## Security

- Configure the Flask `SECRET_KEY` through an environment variable in deployment.
- Never commit credentials, local databases or real student records.
- A SQLite database was already tracked in this repository before the new ignore rules were added. Ignore rules do not erase files from Git history; review the repository history and remove any sensitive data appropriately.

## Technology

Python · Streamlit · Plotly · Pandas · Flask · Flask-SQLAlchemy · SQLite

## Author

Muhammad Rafique
