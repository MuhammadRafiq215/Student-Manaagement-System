# Product roadmap — Northstar School OS

## Product principles

1. One canonical student profile connects admissions, academics, attendance, billing, communication and reporting.
2. Role-specific workspaces serve school leadership, administrators, teachers, students and parents/guardians.
3. High-priority tasks and exceptions come first; records remain searchable and exportable.
4. Use accessible contrast, clear status labels, useful empty states and responsive layouts.
5. Protect student information through least-privilege permissions, audit trails and minimal data exposure.

## Delivery plan

### Platform foundation
- [x] Streamlit workspace with fictional preview records and role-focused navigation
- [x] Django 5.2 LTS + DRF backend and token authentication
- [x] Multi-school membership and tenant-scoped API foundation
- [x] Student record archival instead of permanent API deletion
- [x] Login throttling with Redis cache support
- [x] School signup and owner membership creation
- [x] Admissions, guardians, staff, academic years and school-class models/API
- [x] Subjects, class-subject teacher assignments, timetable slots and enrolments
- [x] Attendance, assessments, grade entries, fees, notifications and audit-event API foundations
- [x] Teacher academic querysets and writes restricted to assigned classes/subjects
- [ ] Student account-to-profile and verified guardian account relationship workflow
- [ ] Authenticated invitation, membership lifecycle and token revocation
- [ ] Streamlit integration against a verified deployed API

### Core school operations
- [ ] Complete admissions-to-enrolment workflow
- [ ] Timetable conflict validation for rooms, classes and teachers
- [ ] Attendance register workflow with absence follow-up
- [ ] Assignments, assessment scheduling, gradebook and report cards
- [ ] Student and guardian portals backed by verified identity relationships

### Administration and community
- [ ] Fee plans, invoices, scholarships and payment reconciliation
- [ ] Announcements, calendar, messaging and notification preferences
- [ ] Library, transport, inventory and document management
- [ ] Audit history, retention controls and configurable reports

### Production readiness
- [ ] PostgreSQL operations, backups and restore drills
- [ ] Token expiry/revocation, MFA, monitoring and independent security review
- [ ] Accessibility, localization and mobile-responsive review
- [ ] Performance testing and deployment monitoring

## Definition of done

A feature is complete only when it has validated inputs, server-side permission checks, useful error/empty states, persistence where appropriate, tests, documentation and an audit trail for sensitive changes.

## Current limitations

The Streamlit preview still includes fictional/session-only data and its role navigation is not authentication. The API's live deployment and Streamlit integration are not verified. Teacher access is assignment-scoped for class, class-subject, timetable, enrolment, attendance, assessment and grade endpoints; broader teacher-visible endpoints still require review. Guardian/student self-service identity linking is not complete. Do not use real student information until production controls and independent security review are complete.
