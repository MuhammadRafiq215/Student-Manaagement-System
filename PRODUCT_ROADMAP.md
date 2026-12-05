# Product roadmap — Northstar School OS

## Product principles

1. One canonical student profile connects admissions, academics, attendance, billing, communication and reporting.
2. Role-specific workspaces serve school leadership, administrators, teachers, students and parents/guardians.
3. High-priority tasks and exceptions come first; records remain searchable and exportable.
4. Use accessible contrast, clear status labels, useful empty states and responsive layouts.
5. Protect student information through least-privilege permissions, audit trails and minimal data exposure.

## Delivery plan

### Foundation
- [x] Streamlit showcase with fictional records and administrator/teacher/student preview navigation
- [x] Django REST API with school membership, tenant-scoped student records and login throttling
- [x] Student record retention protection
- [x] Student accounts linked to canonical student profiles
- [x] Guardian-to-student relationships and role-based record filtering
- [ ] Authenticated Streamlit-to-Django integration
- [ ] Automated invitation and membership lifecycle

### Core school operations
- [ ] Admissions and enrolment
- [ ] Classes, sections, subjects, academic years and timetables
- [ ] Attendance registers and absence notifications
- [ ] Assignments, assessments, gradebook and report cards

### Administration and community
- [ ] Fee plans, invoices, scholarships and payment reconciliation
- [ ] Parent/guardian portal and verified family relationships
- [ ] Announcements, calendar, messaging and notification preferences
- [ ] Library, transport, inventory and document management
- [ ] Audit history and configurable reports

### Production readiness
- [ ] PostgreSQL operations, backups and restore drills
- [ ] Token lifecycle, MFA, monitoring and independent security review
- [ ] Accessibility, localization and mobile-responsive review
- [ ] Performance testing and deployment monitoring

## Definition of done

A feature is complete only when it has validated inputs, server-side permission checks, useful error/empty states, persistence where appropriate, tests, documentation and an audit trail for sensitive changes.

## Current limitations

The Streamlit preview still uses fictional sample records in session state; its role selector is not authentication. The API backend is not yet deployed or connected to Streamlit. Guardian relationships currently require trusted provisioning through Django admin and must not be self-asserted. Do not use real student information until production controls and independent security review are complete.
