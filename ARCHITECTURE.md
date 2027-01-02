# Northstar architecture

## Selected stack

Northstar uses **Streamlit for the current presentation layer** and **Django 5.2 LTS + Django REST Framework for the backend/API**, with PostgreSQL as the production database target.

Django replaces the former Flask application with a mature ORM, migrations, authentication integration, an administration site and structured API permissions. Streamlit remains the deployed preview interface; it is not a replacement for backend authentication or persistence.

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
5. Only school owners and administrators can modify student records; other active members have read-only access.
6. Student records cannot be hard-deleted through the API. Administrators should archive records using the `inactive` or `withdrawn` status so historical academic and administrative references are not silently destroyed.
7. A client-supplied school ID is never trusted without a matching active membership.

Apply this tenant-scoping rule to every future domain object: classes, sections, subjects, attendance, assessments, fees, invoices, guardians, messages, documents and reports. Deny cross-school access by default.

## Local development

Install root dependencies, then from `backend/` set `DJANGO_DEBUG=true` and a local-only `DJANGO_SECRET_KEY`, run `python manage.py migrate`, `python manage.py createsuperuser`, and `python manage.py runserver`. Run tests with `python manage.py test`.

The backend uses SQLite locally by default. Set `DATABASE_URL` to a PostgreSQL connection URL for a production-like environment.

## API authentication

The API supports Django REST Framework token authentication and session authentication. Obtain a token from `POST /api/token/` with a Django user's username and password. Send it as `Authorization: Token <token>`. School-scoped resources also require `X-School-ID` for a school where the user has an active membership. The token-login endpoint is protected by a DRF scoped throttle of five attempts per minute per client IP. This relies on Django's configured cache backend. Set `CACHE_URL` to a Redis connection URL in production; Django's built-in Redis cache backend then shares throttle counters across application workers. Without `CACHE_URL`, local-memory cache is used for development and CI, and a runtime warning is emitted when `DEBUG` is false. Do not deploy multiple production workers without configuring Redis. This is a basic abuse-control measure, not a substitute for MFA, account lockout policy, monitoring, or token expiry/revocation.

## Cross-school relationship validation

School-owned API serializers validate submitted foreign-key relationships against the active `X-School-ID` context before saving. This applies to linked academic and finance records as well as guardian relationships. Regression tests use fictional records in two schools to verify that an invoice cannot reference another school's student, a payment cannot reference another school's invoice, and an enrollment cannot attach a local student to a foreign school's class. These API checks complement tenant-scoped querysets; they do not replace database-level integrity controls for trusted internal jobs or direct ORM writes.

## Streamlit and Django integration status

The Streamlit workspace is already connected to the Django API for a defined set of authenticated school workflows; it is not accurate to describe the whole frontend as an unintegrated preview. The root `streamlit_app.py` resolves `NORTHSTAR_API_URL`, uses the shared `northstar_api.py` request/pagination/authentication helpers, and imports the specialist operations adapter in `northstar_operations_ui.py`.

The README's current connected-workflow inventory includes token sign-in, school membership lookup and selection, owner registration and password reset, student/staff invitations, student learning and assignment workflows, teacher feedback, guardian messaging, student/admissions/guardian/staff records, academic years, classes, subjects, timetables, attendance, fees and audit records. The seven specialist operational workspaces use the relational Django app under `backend/institute_ops/`; their model, lifecycle and API details are maintained in `INSTITUTE_OPERATIONS.md`. The older `/api/operations/` JSON register remains for compatibility and is not the source of truth for those specialist workflows.

This integration is partial rather than production-complete. The public overview and preview data remain fictional; some domain foundations are API-only or still lack complete frontend workflows. The README's **Honest implementation status** and `INSTITUTE_OPERATIONS.md` are the feature-level sources of truth. Update this section whenever a workflow moves from API foundation to connected UI, or when a connected workflow is materially changed.

## Production-readiness boundary

This is a foundation, not a production certification. Before real student data is used, complete the remaining domain workflows and review the production identity lifecycle, secure secret management, PostgreSQL operations, backups and restore drills, audit trails, monitoring, privacy/retention controls, accessibility and an independent security review. Configure HTTPS at the hosting layer. Verify the deployed Streamlit-to-Django connection and dependent services independently; passing CI does not establish live availability. Never rely on UI-only role selection for authorization.

## Teacher attendance authorization

Bulk attendance submission is checked against the authenticated teacher's active class-subject assignment. If a teacher membership is restricted to a campus, the selected class must belong to that same campus. A school membership or a client-supplied school identifier alone does not grant permission to mark any class register. Owner, administrator and principal workflows retain their existing school-scoped permissions. Regression tests cover unassigned-class and out-of-campus attempts with fictional records.

## Teacher gradebook authorization

Bulk gradebook submission requires the authenticated teacher to own the assessment's class-subject assignment. When the teacher's active school membership is restricted to a campus, the assessment's class must belong to that same campus. A valid school membership and subject assignment do not override the campus boundary. Regression coverage verifies that an out-of-campus gradebook submission is denied without writing grade entries.

## Current runtime and Flask retirement contract

The active frontend entry point is the root `streamlit_app.py`; the API is the Django project under `backend/`. The root `requirements.txt` installs Streamlit and shared dependencies, including Django, for the hosted workspace; `backend/requirements.txt` contains the Django API runtime dependencies. The Render Blueprint sets `rootDir: backend` and starts `backend/start.sh`, which validates deployment configuration, applies Django migrations and launches `config.wsgi:application` with Gunicorn.

Flask is not declared in either active requirements manifest. `backend/config/wsgi.py` is Django's WSGI adapter and must not be mistaken for a legacy Flask application. Keep this boundary protected by `ActiveArchitectureTests` in `backend/test_deployment_config.py`, which checks the maintained dependency manifests and Streamlit/Django deployment entry points.

Before removing any remaining historical Flask reference or artifact, inventory imports, deployment manifests, CI, documentation and Git history. Retain compatibility code until its consumers are migrated and tested. Do not remove WSGI/ASGI adapters, alter deployment entry points, or make destructive database changes as part of cosmetic cleanup.

Run the architecture regression checks with:

```bash
python -m unittest backend.test_deployment_config -v
```

A passing configuration test proves repository structure only; it does not prove live Streamlit, API, PostgreSQL, Redis or SMTP availability. Verify those services independently before claiming production readiness. Public preview and automated tests must continue using fictional data.
## Streamlit API collection pagination

The Streamlit API adapter must consume every page returned by Django REST Framework. The backend uses page-number pagination with a page size of 50; reading only the first `results` array silently hides records once a school exceeds that limit. `northstar_api.collect_paginated_records` requests pages in order, stops only when the API reports no next page, preserves unpaginated list responses, and raises a clear error if its 100-page safety ceiling is reached rather than presenting incomplete records as complete. Keep the page size owned by the API; do not infer that a single response contains the entire school register.


The student register must use the shared `api_records("/api/students/")` collection adapter. Do not read only the first response's `results` field from `api_request`; that bypasses pagination and can hide enrolled students beyond the first page. The Streamlit API boundary test suite includes a source-level integration guard for `students_frame` so this collection path remains connected to the pagination helper.


## Streamlit API authentication failure handling

The shared Streamlit API request boundary handles authentication and authorization status consistently. A Django 401 Unauthorized clears the client token, username, school memberships, active school and advances the school-picker widget-key generation without mutating an already-rendered widget, then returns the user to sign-in; this prevents a stale school identity from remaining active after token expiry. A 403 Forbidden preserves the valid session and active school while showing a safe permission message, because a denied operation does not mean the user's authentication has expired. Keep this behavior in northstar_api.handle_api_status and cover both state transitions with fictional-state unit tests. The backend remains authoritative for all permissions and tenant checks; clearing browser state is session hygiene, not an authorization control.


## Expired-session rendering boundary

The source-level regression tests for this boundary inspect Python AST nodes and dotted call targets rather than relying on quote style or `ast.unparse` formatting. This keeps the checks stable across equivalent Python source formatting.

When the Django API returns 401, the Streamlit request adapter clears the client identity context, stores a one-time sign-in notice, and immediately calls `st.rerun()`. This prevents the remainder of a page from continuing to render school-scoped information after the API has rejected the session. The sign-in page consumes the notice once. A 403 remains an operation-level permission denial and does not clear or rerun the authenticated session. This client behavior complements, but never replaces, Django's server-side membership and tenant authorization.



## Deterministic academic register pagination

The `ClassSubject` and `GradeEntry` API collections have explicit, stable default ordering that begins with the owning school and academic parent identifiers, followed by the student/subject identifier and primary key. This avoids database-dependent row order when page-number pagination is used and makes repeated reads predictable across workers. Preserve the school-scoped filters in `SchoolScopedViewSet`; ordering is not an authorization boundary and must never replace tenant filtering. `AcademicRegisterOrderingTests` protects these model ordering contracts. The additive migration changes model options only; it does not rewrite or delete academic records.
