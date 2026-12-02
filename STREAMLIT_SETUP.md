# Streamlit preview and deployment

The repository now includes a Streamlit showcase entry point alongside the original Flask application.

## Run locally

```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
streamlit run streamlit_app.py
```

## Deploy on Streamlit Community Cloud

1. Sign in to Streamlit Community Cloud and connect your GitHub account.
2. Select this repository and the `main` branch.
3. Set the app file path to `streamlit_app.py`.
4. Deploy. The dependency list is read from `requirements.txt`.

## Important product status

- This is an interactive **demo preview** with fictional sample records held in Streamlit session state.
- The role selector is a UI preview only; it is **not authentication or authorization**.
- Student changes are temporary to the current session and are not persisted to a shared database.
- Do not enter real student, parent, staff, health, or other sensitive information.
- Before production, implement secure sign-in, server-side role permissions, persistent storage, audit logging, backups, data-retention rules, and privacy controls.
- The original Flask application remains in the repository; this Streamlit entry point does not silently replace it.

## Security note

The legacy repository previously tracked a SQLite database file. The new ignore rules prevent future database files from being added, but do not remove a file already tracked in Git history. Review the existing database and repository history, remove any real personal data, and rotate any credentials that may have been exposed before using the repository with real school data.
