# Project status

**Last repository update:** 6 December 2026  
**Default branch:** `main`

## Implemented

- Streamlit presentation preview with administrator, teacher and student workspace previews.
- Fictional student/faculty data, student search and filters, attendance and academic charts, announcements and CSV export.
- Django 5.2 LTS + Django REST Framework backend foundation.
- School and school-membership models, tenant-scoped student records and per-school admission-number uniqueness.
- Authenticated school listing and student API endpoints.
- API-backed school operations for admissions, academic years, classes, subjects, timetable, enrollments, attendance, assessments, grades, finance and audit records.
- Membership verification using `X-School-ID`; student writes restricted to school owners and administrators.
- Initial Django migration and tenant-boundary API tests.
- GitHub Actions workflow for Python compilation, Django checks, migration consistency and backend tests.
- Public Community Learning Hub available without sign-in, with searchable links to curated learning, family/wellbeing and digital-safety resources.
- School announcements v1: persistent school-scoped drafts and published notices, audience-specific feeds, role-checked publishing and audit events.
- Family Portal v1: owner/admin-only guardian account linking by unique exact email match after an explicit school identity-verification attestation; guardian-only endpoint returns linked active children, preference-controlled attendance summaries and family-facing published notices.
- Guardian account links are audited; guardian user assignment is read-only through the generic guardian serializer; one guardian account per school is enforced by a database constraint.
- Legacy Flask source files, Flask dependencies and the tracked SQLite database removed from the current branch.

## Not yet complete

- Streamlit includes Django token sign-in and school registration, school membership selection, and API-backed workflows for the domain features that are implemented. Public preview records remain fictional and session-only.
- Streamlit now displays a database-aware readiness indicator so configuration, API availability and database connectivity are not confused.
- The Render API deployment is configured with Neon PostgreSQL; live end-to-end verification of database-backed workflows is still required.
- Attendance register now saves a whole class register through one atomic API request, validates the school/class/student scope, records the marking user and writes an audit event. The Streamlit screen reports failure without leaving a partially saved register.
- Advanced guardian self-service (grades, billing statements, documents and messaging), full assessment/gradebook workflows, persistent school-authored public notices and comprehensive reporting remain future work.
- Community Learning Hub links to external providers; Northstar does not claim to verify third-party availability, collect learner information through those links, or provide professional wellbeing support.
- The new CI workflow has been added; its first successful run still needs confirmation.
- Guardian account linking requires an administrator to verify the guardian's identity and email outside Northstar before confirming the link. The first release does not provide self-service invitations or email verification.
- Streamlit Community Cloud redeployment and live behavior have not yet been independently verified.

## Data and history note

The old tracked SQLite file is absent from the current branch, but deleting it in a new commit does not erase it from earlier Git history. If it ever held real personal information or credentials, treat that historical copy as exposed and arrange history cleanup and credential rotation before sharing the repository further.
