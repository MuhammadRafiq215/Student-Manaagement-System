# Product roadmap — Northstar School OS

This roadmap uses common workflows documented by established school platforms as reference points. It is an original product plan, not a copy of another vendor's interface or code.

## Product principles

1. One canonical student profile should connect admissions, academics, attendance, billing, communication and reporting.
2. Every workspace should be role-specific: school leadership, administrators, teachers, students and parents/guardians.
3. Put high-priority tasks and exceptions first; keep routine records searchable and exportable.
4. Use consistent page structure, accessible contrast, clear status labels, useful empty states and responsive layouts.
5. Protect student information by default: least-privilege permissions, audit trails, secure sessions and minimal data exposure.

## Reference patterns

- **OpenEduCat:** broad school operations across admissions, SIS, attendance, gradebook, exams, timetable, fees, library, transport and parent communication.
- **Toddle:** connected teaching and learning workflows, including curriculum planning, assessments, portfolios, report cards, family communication, behavior/wellbeing and analytics.
- **PowerSchool:** student and family portals centered on schedules, attendance, grades, assignment details, bulletins and teacher communication.

These references inform feature coverage and workflow design. Northstar should keep its own information architecture, visual identity and implementation.

## Delivery phases

### Phase 1 — Product foundation
- [x] Streamlit showcase shell and role-preview navigation
- [x] Dashboard, student directory, attendance and academic overview
- [x] Fictional demo records, filters and CSV export
- [ ] Modular page files and shared service/data-access layer
- [ ] Automated tests and continuous integration

### Phase 2 — Core school operations
- [x] Token sign-in and initial school-owner registration with school membership creation
- [ ] Full account lifecycle hardening: email verification, recovery, invitations and production-grade abuse controls
- [ ] RBAC for administrator, teacher, student and parent/guardian
- [ ] Admissions, enrolment and student profiles
- [ ] Classes, sections, subjects, academic years and timetables
- [ ] Attendance registers and absence notifications
- [x] Assessment creation, atomic gradebook and permission-scoped progress summaries
- [x] Official report-card foundation: reporting periods, school-defined grading scales, frozen subject snapshots, teacher feedback, independent administrator approval and controlled publication

### Phase 3 — Administration and community
- [ ] Fee plans, invoices, scholarships and payment reconciliation
- [x] Family Portal v1: audited guardian-account linking, linked-child visibility, attendance summaries and family announcements
- [x] Extended guardian portal v2: published official report cards, subject results, teacher/principal comments and PDF downloads
- [ ] Further guardian portal: billing statements, document access and secure messaging
- [x] School announcements v1: persistent drafts, controlled publishing, audience targeting and audit history
- [ ] Calendar, direct messaging and notification preferences
- [x] Public Community Learning Hub with curated external learning, family/wellbeing and digital-safety resources
- [ ] Library, transport, inventory and document management
- [ ] Behavior, wellbeing and safeguarding workflows with strict access controls

### Phase 4 — Intelligence and production readiness
- [x] Academic subject-performance insights and configurable grading policies
- [ ] Broader leadership analytics across attendance, finance, staffing and institutional operations
- [ ] Data import/export, validation and audit history
- [ ] Database migrations, backups, restore drills and retention policies
- [ ] Accessibility, localization and mobile-responsive review
- [ ] Security review, performance testing and deployment monitoring
- [ ] Verified student-account linking and student self-service portal (blocked until a safe, school-attested student identity-linking workflow exists)
- [ ] REST API and installable PWA/mobile-friendly experience

## Definition of done

A feature is not complete merely because it appears on screen. It needs validated inputs, permission checks, useful error and empty states, persistence where appropriate, tests, documentation and an audit trail where sensitive records are changed.

## Current limitations

The Streamlit app offers a fictional public preview and a visible school sign-in / school-owner registration journey backed by the Django API. Preview records remain fictional and session-only. School registration currently creates the first owner account and school membership; email verification, password recovery, invitations and production-grade abuse controls remain outstanding. A student self-service portal is intentionally withheld until each student can be securely linked to a verified school record. Do not use real student data until deployment, security and operational controls have been independently reviewed.
