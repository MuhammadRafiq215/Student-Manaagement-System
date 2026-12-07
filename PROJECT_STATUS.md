# Project status

**Last repository update:** 6 December 2026  
**Default branch:** `main`

## Implemented

- Streamlit presentation preview with administrator, teacher and student workspace previews.
- Public visitor Overview redesigned as a school-first institutional landing page with responsive school/campus photography, school registration and sign-in calls to action, feature storytelling and reduced-motion-aware interactions.
- Owner/admin Overview now includes a live six-part school launchpad for academic year, main campus, departments, class sections, subjects and staff, with completion progress and direct workflow links.
- Corrected teacher record scoping when a teacher has no campus assignment: academic records are restricted to the teacher's actual class/subject assignments rather than returning no assigned records or exposing school-wide data.
- Public sidebar now leads with Overview, Register School and Sign in; the generic school-community welcome banner is removed.
- Streamlit's viewer toolbar mode is configured to hide developer actions from ordinary viewers.
- Dedicated School Registration navigation alongside a separate sign-in journey; registration continues to use the verified school-owner signup API.
- Sidebar workspace search removed; refreshed Northstar colour surfaces and restrained CSS micro-interactions respect reduced-motion preferences.
- Secure sign-out revokes the current Django REST Framework API token, with a regression test.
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
- Academic Progress v1: teachers can create assessments for assigned class subjects and save gradebooks atomically; scores are range-checked against maximum marks and class rosters, with an audit event for each bulk save.
- Official Report Cards v1: school owners/admins configure academic reporting periods and complete 0–100 grading scales; generate class report-card drafts from gradebook snapshots; teachers add feedback only to their assigned subjects; an independent school administrator approves submitted cards; authorised administrators publish cards for eligible guardians.
- Published report cards include frozen subject results, school grading labels, teacher feedback, reviewer comments and a printable PDF. Guardians see only published cards for linked children with academic updates enabled.
- Academic insights show subject-level progress averages and learner summaries based on records visible to the signed-in role.
- Permission-scoped progress summaries: school owners/admins see school results, teachers see only assigned classes, and guardians see only linked children whose academic-update preference is enabled. Summaries use assessment weights and do not invent letter-grade boundaries.
- Guardian account links are audited; guardian user assignment is read-only through the generic guardian serializer; one guardian account per school is enforced by a database constraint.
- Legacy Flask source files, Flask dependencies and the tracked SQLite database removed from the current branch.

## Not yet complete

- School access journey: public visitors land on sign-in / create-school; school-owner registration creates an inactive owner account and school membership, then sends a single-use email verification link. Unverified owners cannot sign in. Password reset uses one-hour single-use tokens and revokes existing API tokens after success. Login, signup, reset and invitation endpoints are throttled.
- Family Portal v2: verified guardians can review published official report cards for linked children, inspect subject-level results and teacher/principal comments, and download the school's published report as a PDF. The API remains the authority for linked-child, publication and academic-update filtering.
- Visual identity refresh: a colour-forward Northstar palette, indigo/violet/teal/coral/amber accents, gradient hero surfaces, distinct module treatments, higher-contrast active navigation and a responsive deep-indigo sidebar replace the previously muted all-white workspace treatment.
- Streamlit now displays a database-aware readiness indicator so configuration, API availability and database connectivity are not confused.
- A Render Blueprint exists in the repository, but the API is not confirmed deployed. Live end-to-end verification of database-backed workflows remains outstanding.
- Attendance register now saves a whole class register through one atomic API request, validates the school/class/student scope, records the marking user and writes an audit event. The Streamlit screen reports failure without leaving a partially saved register.
- Report-card v1 does not yet include attendance/behavior narrative sections, configurable weighted subject credits, multi-language report templates, school logos/signature images, or bulk ZIP delivery of PDFs.
- Assignments & homework v1: assigned teachers and school leaders can create and publish tasks; enrolled students submit written responses; assigned teachers can grade and return feedback. Submissions are unique per student and assignment, and graded work is immutable to students.
- Rubric assessment v1: assignments can define up to 12 criteria whose maximum points must sum to the assignment total; teachers record criterion-level marks and feedback; students see the returned breakdown. Late submissions are flagged for review without being silently rejected.
- Private family messaging v1: guardian and teacher messages are limited to linked guardian relationships with academic updates enabled and teachers assigned to the student's active class enrolment. Message content is not copied into audit details.
- Broader leadership intelligence across finance, staffing, transport, admissions and attendance remains future work.
- Community Learning Hub links to external providers; Northstar does not claim to verify third-party availability, collect learner information through those links, or provide professional wellbeing support.
- New account-security and student-learning API tests cover school-owner email verification, verification resend, password-reset token revocation, school-issued student invitations, assignment submission/grading, and parent–teacher message authorization. CI must pass on this branch before merge.
- Guardian account linking requires an administrator to verify the guardian's identity and email outside Northstar before confirming the link. The first release does not provide self-service invitations or email verification.
- Account email flows require a trusted SMTP provider configured through environment variables (`EMAIL_HOST`, `EMAIL_PORT`, `EMAIL_HOST_USER`, `EMAIL_HOST_PASSWORD`, `EMAIL_USE_TLS`, `DEFAULT_FROM_EMAIL`). Without email configuration, school registration and student invitations deliberately return a service-unavailable response. Password-reset requests keep a generic response to reduce account enumeration.
- Student invitation links are single-use, expire after 48 hours and are tied to the student's recorded email address. Account-action tokens are stored as SHA-256 hashes, not raw tokens. A shared cache backend is still required for reliable cross-worker throttling in production.
- Streamlit Community Cloud redeployment and live behavior have not yet been independently verified. The API host is not confirmed deployed; configure SMTP secrets and test verification/reset/invitation emails before enabling real registrations.
- Progress summaries remain live analytical views. Official report cards are separate frozen snapshots and become family-visible only after independent approval and publication.

## Data and history note

The old tracked SQLite file is absent from the current branch, but deleting it in a new commit does not erase it from earlier Git history. If it ever held real personal information or credentials, treat that historical copy as exposed and arrange history cleanup and credential rotation before sharing the repository further.


## Northstar Live milestone — in progress

- Every major school workspace heading now uses a topic-specific school/learning photograph with a dark, accessible text overlay, responsive layout and subtle hover zoom.
- Sidebar navigation items now have small, feature-relevant photographic thumbnails; the Overview module directory uses matching image cards.
- Added restrained entrance, hover and floating/orbit motion. CSS honours `prefers-reduced-motion` so motion-sensitive visitors can opt out.
- API readiness now checks database connectivity and the configured cache backend, and reports whether SMTP settings are present without exposing secrets.
- Added `backend/check_deployment.py`, a fail-fast production configuration validator for the secret key, PostgreSQL runtime/migration URLs, shared Redis cache, SMTP settings, secure mail transport and public host configuration.
- API startup runs the deployment validator before migrations. Render Blueprint now declares database, cache and SMTP settings as private environment variables.
- README includes the deployment sequence, secret handling, email smoke test, API health/readiness checks and an institutional data-protection gate.
- **Not yet live:** no cloud API host, Redis instance, SMTP account or production credentials have been provisioned from this repository session. The account's hosting-provider verification/billing requirements also remain unresolved. No real school records should be entered until an institution-approved deployment and backup/security controls are verified.
- The current Render Free blueprint is a starter preview configuration, not a recommendation for real institutional records. A school or adult institution account holder must approve and own production hosting and service accounts.
