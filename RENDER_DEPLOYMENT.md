# Render deployment checklist

This guide deploys the Django API as a Render Blueprint while keeping Streamlit Community Cloud as the frontend and the existing Neon PostgreSQL project as the persistent database.

## 1. Review the Blueprint

In Render, create a new Blueprint from this GitHub repository:

- Blueprint name: `northstar` (must be unique in the workspace)
- Branch: `main`
- Blueprint path: `render.yaml`

The Blueprint creates `northstar-api` in the Singapore region on the Free plan. Its service root is `backend`; the build and start commands are already declared in `render.yaml`.

Do not create a second API service manually if the Blueprint is already creating `northstar-api`.

## 2. Supply private Neon database values

Use the existing Neon project, production branch, database and role.

| Render variable | Value to copy from Neon |
|---|---|
| `DATABASE_URL` | Pooled connection string; hostname contains `-pooler` |
| `DATABASE_URL_UNPOOLED` | Direct connection string; hostname does not contain `-pooler` |

In the Neon Console, open the project's **Connect** dialog. Copy the pooled URL with connection pooling enabled. Then turn connection pooling off and copy the direct URL.

Paste each value into the matching Render Blueprint prompt. These URLs contain database credentials. Never paste them into ChatGPT, GitHub issues, source code, screenshots or public logs.

The Blueprint already generates `DJANGO_SECRET_KEY` and sets `DJANGO_DEBUG=false`. Do not replace the generated secret with a value committed to the repository.

## 3. Deploy and inspect

1. Submit the Blueprint configuration.
2. Wait for the initial build and deployment to finish.
3. Open the service's deploy logs and confirm dependency installation, static collection, database migrations and Gunicorn startup complete without errors.
4. Open `https://<service-name>.onrender.com/health/`.
5. Confirm HTTP 200 and the response:

```json
{"status":"ok","service":"northstar-api"}
```

A green GitHub check does not prove that Render deployed or that the database connection works. Verify the live health endpoint yourself.

## 4. Connect Streamlit only after API verification

In Streamlit Community Cloud, open the app's Secrets settings and add:

```toml
NORTHSTAR_API_URL = "https://<service-name>.onrender.com"
```

Use the actual Render service hostname. Do not add a trailing slash or `/api`. Keep the URL in Streamlit's private secrets settings rather than committing it.

Then test authentication and school membership using fictional test data.

## 5. Free-tier and privacy limits

Render Free services spin down after 15 minutes without inbound traffic and can take about a minute to wake. The local filesystem is ephemeral. Free Postgres databases expire after 30 days. Northstar keeps Neon because it is the existing persistent database and is separate from the Render web service.

Render Free is for a fictional-data preview and development, not real school operations. Do not enter real student, guardian, staff, attendance, assessment or financial records. Do not rely on the Render filesystem for uploads, SQLite, backups or other persistent data.

## 6. If deployment fails

- **Database connection error:** check that both values came from the same Neon project, branch, database and role; confirm the pooled URL has `-pooler` and the direct URL does not.
- **Migration error:** inspect the Render logs. Do not delete or reset the Neon database. Preserve the error and investigate a reversible migration fix.
- **Health check fails:** inspect startup logs and confirm the process binds to Render's `PORT` (the provided start script does this).
- **Static collection fails:** inspect dependency installation and Django settings; do not remove WhiteNoise or static configuration without a tested replacement.
- **Streamlit cannot connect:** verify `NORTHSTAR_API_URL` is the exact HTTPS service base URL and that `/health/` is healthy.

## 7. Before production

A successful free preview is not a production release. Before real school records are allowed, move to an appropriate production hosting plan, configure and test backups/restores, monitoring and controlled migrations, complete tenant and personal-record authorization, and obtain an institutional privacy/security review.
