# Northstar architecture

## Selected stack

Northstar uses **Streamlit for the current presentation layer** and **Django 5.2 LTS + Django REST Framework for the backend/API**, with PostgreSQL as the production database target. Django replaces the former Flask application; Streamlit remains the deployed preview interface.

## Repository boundaries

- `streamlit_app.py`: interactive product preview using fictional data only.
- `backend/`: Django project, domain models, API, tenant access checks and backend tests.
- `requirements.txt`: shared Python dependencies.
- `PRODUCT_ROADMAP.md`: product capabilities and delivery phases.

## Multi-school security model

1. A `School` is a tenant boundary.
2. A `SchoolMembership` links an authenticated Django user to a school and assigns a school-scoped role.
3. Every student record belongs to exactly one school.
4. API requests identify the intended school using `X-School-ID`; the backend verifies active membership before returning or creating tenant data.
5. Owners and administrators can access the school-wide student directory. Teachers retain school-level read access pending class assignment support.
6. Student-role accounts can retrieve only the student profile explicitly linked to their login account.
7. Parent/guardian accounts can retrieve only active student profiles linked through `GuardianStudentLink`. Deactivating a link immediately removes this access.
8. Guardian links are unique per student/guardian pair, and model validation rejects links whose declared school differs from the student's school.
9. Only school owners and administrators can create or modify student records.
10. Student records cannot be hard-deleted through the API. Archive records using `inactive` or `withdrawn` status.

Apply tenant scoping to every future domain object: classes, sections, subjects, attendance, assessments, fees, invoices, messages, documents and reports. Deny cross-school access by default.

## Local development

Install root dependencies, then from `backend/` set `DJANGO_DEBUG=true` and a local-only `DJANGO_SECRET_KEY`, run `python manage.py migrate`, `python manage.py createsuperuser`, and `python manage.py runserver`. Run tests with `python manage.py test`.

The backend uses SQLite locally by default. Set `DATABASE_URL` to a PostgreSQL connection URL for a production-like environment.

## API authentication

The API supports Django REST Framework token authentication and session authentication. Obtain a token from `POST /api/token/` with a Django user's username and password. Send it as `Authorization: Token <token>`. School-scoped resources require `X-School-ID` for a school where the user has an active membership. The token-login endpoint is protected by a DRF scoped throttle of five attempts per minute per client IP. Configure `CACHE_URL` with Redis in production so counters are shared across workers. Local-memory cache is for development and CI only. This basic abuse control does not replace MFA, token expiry/revocation or monitoring.

## Production-readiness boundary

This is a foundation, not a production certification. The Streamlit preview is not yet integrated with the API. Before real data is used, implement account lifecycle and invitation, production identity controls, PostgreSQL operations, backups and restore drills, audit trails, privacy/retention controls, monitoring, accessibility and an independent security review. Guardian links must be provisioned through a trusted school-administrator workflow; do not allow users to self-assert family relationships. Configure HTTPS at the hosting layer. Never rely on UI-only role selection for authorization.
