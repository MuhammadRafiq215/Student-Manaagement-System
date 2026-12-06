# Northstar architecture

## Selected stack

Northstar uses **Streamlit for the presentation layer** and **Django 5.2 LTS + Django REST Framework for the backend/API**, with PostgreSQL as the production database target. Django replaces the former Flask application. Streamlit remains the product workspace; it is not a substitute for backend authentication or persistence.

## Repository boundaries

- `streamlit_app.py`: interactive product workspace. Preview mode uses fictional data only.
- `backend/`: Django project, domain models, API, tenant access checks and backend tests.
- `requirements.txt`: shared Python dependencies.
- `PRODUCT_ROADMAP.md`: product capabilities and delivery phases.

## Multi-school security model

1. A `School` is a tenant boundary.
2. A `SchoolMembership` links an authenticated Django user to a school and assigns a school-scoped role.
3. Every school-owned record carries a school foreign key.
4. API requests identify the intended school using `X-School-ID`; the backend verifies active membership before returning or creating tenant data.
5. Student and financial records have role-specific access. Student/guardian roles cannot read the school-wide student directory; finance endpoints are owner/administrator only.
6. Teachers may read academic records only for classes and subjects explicitly assigned to them. Attendance, assessment and grade creation must also reference the teacher's assigned class/subject and enrolled student.
7. School-owned serializers reject linked objects from another school.
8. Student records cannot be hard-deleted through the API. Archive records using `inactive` or `withdrawn` status.
9. A client-supplied school ID is never trusted without a matching active membership.

Apply tenant scoping and relationship validation to every future domain object. Do not treat a matching tenant ID alone as proof that a user has a legitimate academic relationship with a record.

## Academic relationship model

- `AcademicYear` owns school classes.
- `SchoolClass` represents a grade/section in an academic year.
- `Subject` is a school subject catalogue entry.
- `ClassSubject` assigns a subject to a class and optionally assigns a teacher.
- `TimetableSlot` belongs to a class-subject assignment.
- `ClassEnrollment` connects a student to a class.
- `AttendanceRecord`, `Assessment` and `GradeEntry` build on these relationships.

For teacher memberships, class, class-subject, timetable, enrolment, attendance, assessment and grade querysets are filtered through explicit assignments. Teacher writes to attendance require an assigned class and active student enrolment; assessment creation requires the assigned class-subject; grade entry requires the assigned subject and active enrolment. School owners and administrators retain school-wide management access.

## Local development

Install root dependencies, then from `backend/` set `DJANGO_DEBUG=true` and a local-only `DJANGO_SECRET_KEY`, run `python manage.py migrate`, `python manage.py createsuperuser`, and `python manage.py runserver`. Run tests with `python manage.py test`.

The backend uses SQLite locally by default. Set `DATABASE_URL` to a PostgreSQL connection URL for a production-like environment.

## API authentication

The API supports Django REST Framework token authentication and session authentication. Obtain a token from `POST /api/token/` with a Django user's username and password. Send it as `Authorization: Token <token>`. School-scoped resources require `X-School-ID` for a school where the user has an active membership. The token-login endpoint is protected by a DRF scoped throttle of five attempts per minute per client IP. Configure `CACHE_URL` with Redis in production so counters are shared across workers. Local-memory cache is for development and CI only. This basic abuse control does not replace MFA, token expiry/revocation or monitoring.

## Production-readiness boundary

This is a foundation, not a production certification. The Streamlit preview and API still require complete institutional workflows, verified deployment integration, production identity controls, PostgreSQL operations, backups and restore drills, audit review, monitoring, privacy/retention controls, accessibility and an independent security review. Teacher scoping is now class/subject-aware for the listed academic endpoints, but other teacher-visible school resources still need a careful least-privilege review. Never rely on UI-only role selection for authorization. Do not enter real student data into the public preview.
