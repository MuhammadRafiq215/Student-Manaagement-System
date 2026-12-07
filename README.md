# Northstar — Multi-school Management Platform

Northstar is a multi-school management platform in development, with a **Streamlit workspace** and a **Django REST Framework backend**.

## Product workspace

The Streamlit application now has a broad school operations shell with role-specific workspaces, including:

- Overview / command centre
- Admissions and applications
- Students and enrolment
- Parents and guardians
- Staff and teachers
- Classes and subjects
- Timetable and room planning
- Attendance
- Exams and gradebook
- Student Learning Space
- Assignments and homework
- Fees and finance
- Library
- Transport
- Communications and announcements
- Events and calendar
- Reports and analytics
- HR and payroll
- Facilities
- Inventory and stock control
- Procurement and suppliers
- Visitor management
- School settings

The interface uses a consistent multi-colour design system, a persistent Northstar masthead, a compact school identity panel, grouped school-focused navigation, spacious workspace layouts, operational charts and CSV exports. The unauthenticated Overview is a public institutional landing page with school registration and sign-in calls to action, licensed illustrative education photography, responsive feature sections and restrained motion. School registration has its own sidebar destination and continues to use the verified owner-account workflow. Signed-in school owners and administrators also receive a live school launchpad that tracks the academic year, main campus, departments, class sections, subject catalogue and staff directory, with direct links into the existing setup workflows. Library, transport, facilities, HR/payroll, inventory, procurement, visitor management and school events use a shared school-scoped operational-record API for authenticated owner/administrator accounts. Their workspaces support record creation, register views, status changes, CSV exports and audit events. Server-side validation now checks library copy availability and issue/due dates, transport route allocation capacity and duplicate student allocations, inventory movement types and stock balances, and recognised workflow statuses. The guardian Family Portal provides downloadable published report cards and attendance-summary PDFs for verified linked children. The API is available at `/api/operations/` and accepts a `module` filter (`library`, `transport`, `facilities`, `hr`, `inventory`, `procurement`, `visitors`) plus an optional `record_type` filter. Create/update/archive actions are school-scoped and written to the audit log; only owners and administrators can access this operations register in the current role policy. The shared record payload is deliberately extensible; dedicated relational sub-models, barcode circulation, automatic due-date processing, fleet scheduling, full staff leave approval workflow, payroll calculations and payslips, stock valuation, supplier payment integration, and multi-stage purchasing approvals remain future domain-specific work. The Events workspace stores calendar entries as dedicated school event records. Connected workflows include student records, admissions, guardian and staff profiles, academic years, classes, subjects, attendance registers, fee invoices and payment receipts. Signed-in owners/administrators see the full management workspace; teachers get a teaching-focused workspace; students receive a linked-record learning dashboard, assignments and personal progress; guardians receive linked-child reports and private communication with assigned teachers rather than the school-wide student directory.

The seven specialist workspaces now have a dedicated relational domain layer and tenant-scoped API surface under `/api/institute-operations/`. The new app models library titles/copies/loans/reservations; transport vehicles/routes/stops/allocations/inspections; staff attendance/leave/payroll; facilities/spaces/work orders/inspections; inventory items and movement ledger; suppliers/requests/orders/lines/goods receipts; and visitor profiles/visits. Lifecycle endpoints enforce copy availability, route capacity, independent payroll approval, leave review, stock balance, purchase receipt quantities and visitor check-in/out, with school audit events. The older `/api/operations/` JSON register remains a compatibility layer during frontend migration and is not the authoritative domain store for these new models. The specialist Streamlit screens still need to be migrated to these endpoints before the seven workspaces can be described as end-to-end complete.

## Run locally

```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
streamlit run streamlit_app.py
```

## Deployment status and hosting plan

The Streamlit front end remains on Streamlit Community Cloud. The Django API has an optional Render Blueprint in the repository root (`render.yaml`), but Render is **not currently usable for this account** because its signup flow is requesting card verification. Do not add a card or proceed with a paid service just to deploy this project. The Blueprint is retained as a future option if account billing requirements change.

We reviewed alternative providers and documented their current Django compatibility, Neon connectivity, card requirements and free-tier limitations in [HOSTING_OPTIONS.md](HOSTING_OPTIONS.md). No provider in that review is confirmed as a dependable, no-card, production-suitable host for the API. The immediate development path is local Django + the existing Neon PostgreSQL database, with fictional data only in the public Streamlit preview.

The Render Blueprint requests the two Neon database URLs as private dashboard secrets (`sync: false`) and generates a Django secret key. It does not contain database credentials. If Render becomes available later, the pooled Neon URL belongs in `DATABASE_URL` and the direct Neon URL in `DATABASE_URL_UNPOOLED`. The included `backend/start.sh` applies migrations at process startup before starting Gunicorn; before scaling or production use, move migrations to a controlled release step.

Keep the Streamlit frontend's `NORTHSTAR_API_URL` secret set only when a Django API is actually deployed (no trailing `/api`). Do not commit real connection strings, database passwords or Django secret keys.

## Backend and Neon PostgreSQL

The `backend/` directory contains the Django 5.2 LTS + Django REST Framework API. It uses PostgreSQL when `DATABASE_URL` is configured and retains SQLite only as a local/CI fallback.

### Neon connection design

- `DATABASE_URL`: runtime API connection. Use Neon's **pooled** connection string (hostname includes `-pooler`).
- `DATABASE_URL_UNPOOLED`: schema migration connection. Use Neon's **direct** connection string (hostname has no `-pooler`). The Django command entry point switches to this URL for `migrate`, `showmigrations`, `sqlmigrate` and `dbshell`.
- SSL is required when `DJANGO_DEBUG=false`. Django server-side cursors are disabled when a database URL is configured because Neon pooling uses PgBouncer transaction mode.
- `psycopg[binary]` and `dj-database-url` are already included in `backend/requirements.txt`.

Neon recommends pooled connections for normal application traffic and direct connections for schema migrations and other session-dependent operations. See [Neon's connection pooling guide](https://neon.com/docs/connect/connection-pooling) and [connection guide](https://neon.com/docs/get-started/connect-neon).

### Local setup

```bash
cd backend
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
# Copy .env.example to .env and set local values.
# For local SQLite development, leave DATABASE_URL unset.
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

The safe template is in `backend/.env.example`. It contains placeholders only. For hosted account activation, password recovery and student invitations, configure `EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS`, and `DEFAULT_FROM_EMAIL` with a trusted SMTP provider. Public school registration is intentionally unavailable until email delivery is configured. Do not commit SMTP credentials. Never commit a real `.env` file, connection string, database password or Django secret key.

### Connecting the existing Neon project

1. In the existing Neon project, open **Connect** and select the `production` branch, `neondb` database and `neondb_owner` role.
2. Copy the pooled URL into the API host's secret named `DATABASE_URL`.
3. Turn connection pooling off in the Neon Connect dialog and copy the direct URL into `DATABASE_URL_UNPOOLED`.
4. The Render Blueprint generates `DJANGO_SECRET_KEY`, sets `DJANGO_DEBUG=false`, and derives allowed hosts and trusted HTTPS origins from Render's hostname.
5. The included startup script runs migrations with `DATABASE_URL_UNPOOLED`, then starts Gunicorn.
6. Configure the Streamlit app's `NORTHSTAR_API_URL` secret with the Django API's base URL (no trailing `/api`).

Do not send connection strings or passwords in chat, commit them to GitHub, or put them in Streamlit frontend source. Configure database secrets only in the private environment-variable settings of the Django API host. No Neon account, database or credential has been created as part of this code preparation.


## Honest implementation status

**Connected to Django:** token sign-in, school membership lookup and selection, email-verified school-owner registration, single-use password reset, school-admin-issued student invitations, student account linking, student learning dashboard, assignments, written submissions, teacher grading/feedback, private guardian–teacher messages, student records, admissions, guardian/staff profiles, academic years, classes, subjects, timetables, attendance, fees and audit records. The finance workspace calculates billed, received and outstanding totals from invoice/payment records, supports partial payments, and exports the invoice ledger. Fee receipt validation rejects zero/negative payments and payments above the invoice balance.

**Backend API foundations:** admissions, guardian profiles, guardian links, academic years, classes, subjects, timetable slots, class enrolments, attendance, assessments, grade entries, staff profiles, fee invoices, fee payments, notifications, audit events and extensible operational records have school-scoped API endpoints and model foundations. Some are API-only and do not yet have complete frontend workflows.

**Still to complete:** communications and events workflow enhancements, dedicated relational models for library copies and circulation, transport stop sequencing and seat capacity, staff leave approvals and payroll calculations, facilities work-order assignment and inspection schedules, inventory stock ledgers, supplier/purchase approval workflows, visitor check-in/out controls, and full production security review. The public unauthenticated preview stores temporary examples only; authenticated operational records are stored through the Django API. Online payment gateway checkout, automated family billing notices, student file attachments and rubric-based assignment marking are not yet implemented. Student accounts are created only through one-time school-issued invitations; guardians and teachers can message only when the school has an active linked relationship and class assignment.

The unauthenticated preview uses fictional sample records. The sidebar now identifies the environment as an interactive product preview rather than displaying a technical API/database health message; live service readiness is not presented as a claim to public preview visitors. Do not enter real student, parent or staff information in preview mode. The workspace selector is not a substitute for server-side authorization. The API now applies role-based read access as well as write access: school-wide student records are not readable by student or guardian memberships. Student and guardian portals now use linked-record APIs, but deployment verification, SMTP configuration, operational monitoring and a full security review are still required before institutional use.

## Technology

Python · Streamlit · Django 5.2 LTS · Django REST Framework · PostgreSQL · Pandas · Plotly · Requests


### Connected reporting and family finance milestone

- Guardian family records now include fee invoices, payment totals, remaining balances and receipt history only for children connected to that verified guardian record. The Family Portal provides downloadable fee statement PDFs; these are school ledger statements, not payment-gateway confirmations.
- Leadership reports now aggregate the selected school's student directory, attendance register, admissions, fee invoices/payments and operational records, with CSV exports for enrolment, attendance, fee reconciliation and operations summaries. Access is restricted to school owners and administrators.
- The communications workspace includes the signed-in member's school notification feed alongside audience-scoped announcements and the existing private family–teacher messaging workflow.
- Online payment gateway checkout, automated recurring invoices, parent-initiated payment, notification read-state updates, audited statutory financial statements and full report-card transcript bundles remain future work.


### Operational workspace design milestone

The Library, Transport, Facilities, HR & Payroll, Inventory, Procurement and Visitor Management workspaces now use department-focused operational dashboards. Each dashboard presents relevant register counts and exception queues, structured record-entry forms, searchable and status-filtered registers, and CSV exports. Transport includes route-capacity summaries; Inventory calculates stock balances from movement records and highlights reorder needs; Library highlights overdue loans; HR and Procurement surface pending approvals; Visitor Management highlights visits still checked in.

Operational registers are available only to school owners and administrators in the interface, with the Django API remaining the enforcement layer. Preview entries remain temporary and fictional. These operational records use the extensible operational-record model; they are not yet a substitute for dedicated accounting, payroll, HR compliance, physical library barcode, vehicle GPS, or visitor identity-verification systems. Administrators must validate source data and approval evidence before treating a workflow status as an official decision.

The UI follows Streamlit's documented layout guidance: containers group related content, columns are used for compact KPI and form layouts, and tabs separate distinct register workflows. See the [Streamlit layout guide](https://docs.streamlit.io/develop/concepts/design/layouts-and-containers) and [Streamlit design best practices](https://docs.streamlit.io/develop/concepts/design/best-practices). Server-side authorization remains essential; see [Django REST Framework permissions](https://www.django-rest-framework.org/api-guide/permissions/).


### Institutional onboarding milestone

After the school's registration request is accepted and the account owner completes the configured email-verification process, the owner can sign in to the newly created workspace. The first leadership overview guides the owner through creating the school's first academic year and then displays a concise setup checklist for academic years, class sections and the subject catalogue. The existing Classes & Subjects workspace remains the place to continue configuring the timetable-ready academic structure.

This onboarding flow is an initial school-setup experience, not a complete campus registration or compliance-verification process. School identity verification, campus/building entities, invitation delivery and a full multi-step staff onboarding workflow still require dedicated implementation. The current registration API returns a pending-verification response and does not issue a sign-in token until verification is complete.


### Campus and staff administration milestone

The administration workspace now includes dedicated, school-scoped campus records with unique campus codes, a single designated main campus, address and contact details, active status, and audit-tracked deactivation. Staff profiles can be assigned to a campus, and the Staff & Teachers workspace provides campus registration, a campus directory and a staff register backed by the Django API. Campus and staff APIs are restricted to school owners and administrators, enforce tenant boundaries, and reject staff assignments to campuses belonging to another school. Staff records are administrative profiles only: account invitations, identity verification, role activation, employment contracts and payroll onboarding remain separate workflows and are not implied by creating a staff record.


### Mobile-first registration, staff activation and campus permissions

The welcome page presents school registration as a full-width first action before sign-in, rather than hiding it inside a tab. School owners submit the school name and account details; the identity service reserves the school workspace and sends a one-time email-verification link before activating the owner account. Registration remains unavailable until the API and outbound email delivery are configured.

Staff profiles can be grouped into school-owned departments and assigned to campuses. Owners can invite teachers or administrators by email; administrators can invite teachers only. The one-time invitation is tied to the staff profile's recorded work email, expires after 48 hours, and is consumed when the invitee creates an account. Activation creates the appropriate school membership, links the user to the staff profile, assigns teachers to the profile's campus and records an audit event. The staff invitation and activation routes do not expose a reusable password or create an account before the invitee claims the link.

School memberships can carry a campus assignment. Teachers with a campus assignment receive campus-filtered class, timetable, attendance, enrollment, assessment, assignment, grade, report-card and enrolled-student querysets. School owners and administrators retain school-wide administration. Academic classes can be assigned to a campus. Campus and department records can be deactivated without deleting historical records.

The staff workflow is an account invitation and profile-linking foundation, not a complete HR suite. Employment documents, payroll, leave, contract management, delegated multi-campus administrator policies and invitation delivery monitoring remain future work. Email delivery must be configured in the deployed Django environment before registration or invitations can be used in production.


## Northstar Live deployment milestone

The repository now includes a fail-fast API deployment check at `backend/check_deployment.py`. The API startup script runs it before migrations, so a hosted instance refuses to start if essential production secrets or service URLs are missing. It checks configuration structure only; it does not pretend to prove that SMTP credentials work or that an external database/cache is reachable.

### Required private API environment variables

Configure these in the Django host's private environment settings, not in GitHub source, the Streamlit browser, or chat:

| Variable | Purpose |
|---|---|
| `DJANGO_DEBUG` | Must be `false` |
| `DJANGO_SECRET_KEY` | Random secret generated by the host; at least 50 characters |
| `DATABASE_URL` | Neon pooled PostgreSQL URL for runtime API traffic |
| `DATABASE_URL_UNPOOLED` | Neon direct PostgreSQL URL for migrations |
| `CACHE_URL` | Shared Redis/Valkey URL for throttling across workers |
| `EMAIL_HOST`, `EMAIL_PORT` | SMTP server and port |
| `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD` | SMTP account credentials |
| `EMAIL_USE_TLS`, `EMAIL_USE_SSL` | Enable exactly one secure transport mode |
| `DEFAULT_FROM_EMAIL` | Sender address authorised by the mail provider |
| `DJANGO_ALLOWED_HOSTS` | Public API hostname when not supplied by the host |
| `CSRF_TRUSTED_ORIGINS` | Trusted HTTPS origin when not derived from the host |

The Render Blueprint declares the database, Redis and SMTP values as private, unsynchronised environment variables. The deployment owner must supply them in the host dashboard. Never paste a Neon URL, SMTP password, Redis URL or Django secret into a public issue, commit, screenshot or conversation.

### Launch sequence

1. Have an adult account holder or the school/institution own and approve the cloud hosting, billing, database and email-provider accounts. Do not bypass provider age, identity or payment requirements.
2. Choose a supported Django host appropriate for institutional data. A sleeping/free preview instance is not an approved production environment for real student, guardian or staff records.
3. Create the production PostgreSQL database and shared Redis service. Set the pooled runtime URL and direct migration URL separately.
4. Configure the private SMTP settings using a sender domain the institution controls. Verify the sender with the provider and test delivery to an authorised school administrator.
5. Configure the API host from `render.yaml` (or translate the same environment contract to the institution's chosen host). The startup script validates configuration, applies migrations and starts Gunicorn.
6. Confirm `/health/` returns HTTP 200 and `/ready/` reports database and cache as `ok`. The readiness response reports only whether email settings are present; it does not send mail.
7. Send and receive a test verification email, then test a disposable school-owner registration, verification, sign-in, staff invitation and password reset before opening registration to schools.
8. In Streamlit Community Cloud, set the private app secret `NORTHSTAR_API_URL` to the API base URL with no trailing `/api`. Redeploy the Streamlit app and verify the API status from an administrator account.
9. Configure database backups, point-in-time recovery where available, retention, alerting, log access, incident contacts and a tested restore procedure before onboarding any real institution.

Local configuration can be checked with `cd backend && python check_deployment.py` after setting the variables in the local shell. The script reports missing variable names only; it never prints secret values. A successful structural check is not a substitute for live database, Redis and SMTP tests.

### Data protection gate

The public Streamlit preview continues to use fictional sample data when no authenticated school API is connected. Do not enter real student, parent or staff information until the school/institution has approved the hosting region, access controls, data retention, backups, incident response and applicable privacy obligations. The existing Render Free blueprint is a starter preview configuration, not a production hosting recommendation; the account's provider verification and billing requirements remain unresolved.
