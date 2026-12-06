# Project status

**Last repository review:** 6 December 2026  
**Default branch inspected:** `main`

## Implemented on main

- Streamlit school-management workspace with 18 navigation areas and fictional preview data.
- Django 5.2 LTS + Django REST Framework backend.
- Multi-school School and SchoolMembership foundation with tenant-scoped API endpoints.
- Student archival protection and role-based API permissions.
- School signup, token authentication and login throttling with Redis cache support.
- Admissions, guardian profiles/links, staff profiles and academic-year models/API.
- Classes, subjects, class-subject teacher assignments, timetable slots and class enrolments.
- Attendance, assessments, grade entries, fee invoices/payments, notifications and audit-event foundations.
- Existing CI workflow for compilation, Django checks, migrations and backend tests.
- Flask source and dependencies removed from the active tree; the Streamlit + Django architecture is the active stack.

## Current development branch

`feature/teacher-assignment-boundaries` adds:
- Teacher read access limited to explicitly assigned classes and subjects across class, class-subject, timetable, enrolment, attendance, assessment and grade endpoints.
- Teacher attendance creation restricted to an assigned class and actively enrolled student.
- Teacher assessment creation restricted to an assigned class-subject.
- Teacher grade entry restricted to an assigned subject and enrolled student.
- Regression tests for assigned-class visibility and rejection of attendance writes to unassigned classes.

This branch must not be merged until GitHub Actions passes.

## Not yet complete

- Streamlit API integration and production API deployment are not verified.
- Streamlit preview data remains fictional/session-only; role navigation is not authentication.
- Student account association and verified guardian self-service access are not complete on main.
- Broader least-privilege review is still required for teacher-visible school resources.
- Timetable conflict detection, complete report cards, assignment workflows, family portals and audit review remain outstanding.
- Production PostgreSQL operations, backups, token expiry/revocation, MFA, monitoring and independent security review remain outstanding.

## Data and history note

The legacy SQLite file is absent from the current branch, but deleting it in a new commit does not erase earlier Git history. If it ever held real personal information or credentials, treat that historical copy as exposed and arrange history cleanup and credential rotation before wider distribution. Use fictional fixtures only.
