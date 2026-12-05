# Project status

**Last updated:** 5 December 2026  
**Default branch:** `main`

## Implemented

- Streamlit presentation preview with fictional demo records.
- Django 5.2 LTS + Django REST Framework backend.
- Multi-school tenant models and active school membership checks.
- Owner/administrator write restrictions and student record archival instead of permanent deletion.
- Login throttling with Redis cache support.
- Optional login-account association for each student profile.
- Guardian-to-student relationship records.
- Student accounts are restricted to their own linked profile.
- Guardian accounts are restricted to active, explicitly linked student profiles.
- Automated tests for tenant isolation, role restrictions, record retention, login throttling and student/guardian record scoping.
- Flask source files and dependencies removed from the active source tree.

## Not yet complete

- Streamlit preview is not connected to the Django API; preview data is fictional and session-only.
- Guardian links are provisioned by trusted administrators; no invitation/verification workflow exists yet.
- Teacher access is school-wide until class/subject assignment permissions are implemented.
- No production PostgreSQL instance, production API deployment or verified live redeployment.
- Admissions, classes, timetables, attendance registers, assessments, gradebook, fees, communications, audit logs and reporting remain future work.
- Production token expiry/revocation, MFA, monitoring, backups and independent security review remain outstanding.

## Data and history note

Removing an old SQLite file from the current branch does not erase earlier Git history. If historical files contained real personal information or credentials, treat them as exposed and arrange appropriate history cleanup and credential rotation.
