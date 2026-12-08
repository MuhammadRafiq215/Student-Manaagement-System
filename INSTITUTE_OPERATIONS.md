# Institute operations workflow map

This document describes the specialist workflows implemented by Northstar's Streamlit workspaces and Django domain API. The specialist data is stored in relational models under `backend/institute_ops/`; the older `/api/operations/` JSON register is retained only for legacy compatibility and is not the source of truth for these seven workflows.

## Shared controls

- Every domain record belongs to a school and can be associated with a campus.
- Authenticated requests select the active school using `X-School-ID`. The API verifies active membership, filters records to that school, applies campus scoping where a membership has a campus, and validates related records before linking them.
- The current specialist operations policy grants read and write access to school owners, administrators and principals. The UI role gate is convenience only; API permissions are authoritative.
- Creates, edits and lifecycle actions write school audit events. Audit history is a privileged, read-only resource: only owners, administrators and principals can list or inspect events, and the API filters every result to the active school. Teachers, students and guardians are denied; audit endpoints do not permit writes. Detail resources expose their record history at `GET /api/institute-operations/{resource}/{id}/history/`; the Streamlit register displays that history for the selected record.
- List endpoints are paginated. The Streamlit adapter follows pagination before calculating summaries or resolving linked records.
- Public preview entries are fictional and held in the current browser session. They are not shared school records.

## 1. Library

**Relational records:** `LibraryBook`, `LibraryCopy`, `LibraryLoan`, `LibraryReservation`.

**Streamlit workflow:** create catalogue titles and physical copies; search titles and copies; issue loans to a student or named borrower; return loans; renew open loans; reserve titles for enrolled students; fulfil reservations; verify physical copies; send copies to repair; mark copies lost; restore repaired copies. Overdue loans are calculated from open loans and their due dates and surfaced in the exception queue.

**Lifecycle and safeguards:**
- A physical copy can have only one open loan at a time.
- Issue dates and due dates are validated; due dates cannot precede issue dates.
- Renewals extend the due date by 14 days and are capped at two per loan.
- A pending or ready reservation is unique per student/title. A database constraint protects this invariant against concurrent requests.
- Reservations are allocated in immutable creation-time FIFO order; editable request dates cannot be used to jump the queue. The queue shows pending and ready-for-collection reservations.
- A ready reservation can be issued directly to the student, creating the loan and updating the copy/reservation states in one transaction. Cancelling or expiring a ready reservation releases its copy to the next waiting student. Expiry dates are optional, validated against the request date and enforced through an explicit expiry action in the register.
- Any pending or ready reservation for a title blocks renewal so the next reader is prioritised.
- Returning a loan restores its copy to available or automatically allocates it to the oldest pending reservation. Marking an on-loan copy lost also marks its open loan lost.
- Physical verification records the verification date and verifying account. Repair/lost/withdrawn copies cannot be issued.

**Important endpoints:** `library-books/` (Streamlit catalogue creation uses atomic `create_with_copies/`), `library-copies/`, `library-loans/`, `library-reservations/`; loan actions `{id}/return/` and `{id}/renew/`; reservation queue `queue/` and actions `{id}/fulfil/`, `{id}/issue/`, `{id}/cancel/`, `{id}/expire/`; copy actions `{id}/verify/`, `send_to_repair/`, `mark_lost/`, `restore_available/`; overdue queue `library-loans/overdue/`.

## 2. Transport

**Relational records:** `TransportVehicle`, `TransportDriver`, `TransportRoute`, `TransportStop`, `TransportAllocation`, `TransportInspection`.

**Streamlit workflow:** register vehicles and staff-linked drivers; create routes with ordered stops, a vehicle and a staff driver; allocate students to a route and pickup stop; suspend/reactivate/end allocations; record vehicle inspections and display due-soon or failed/repair follow-ups. Route capacity is shown against active allocations.

**Lifecycle and safeguards:**
- A student cannot have more than one active transport allocation.
- Active allocations cannot exceed the route override or assigned vehicle capacity.
- Pickup stops must belong to the selected route.
- Vehicle registration, staff membership and campus relationships are validated by the API. Routes created through the Streamlit workflow require an active transport-driver profile with a non-expired licence; route and ordered stop creation is atomic.
- Route and allocation changes create audit events; the route detail history shows who changed the record and when.

**Important endpoints:** `transport-vehicles/`, `transport-drivers/`, `transport-routes/`, `transport-stops/`, `transport-allocations/`, `transport-inspections/`; Streamlit route creation uses `transport-routes/create_with_stops/`; allocation action `{id}/transition/`; inspection queue `transport-inspections/due_soon/`.

## 3. HR & Payroll

**Relational records:** school staff profiles, `StaffAttendance`, `LeaveRequest`, `PayrollRun`, `Payslip`.

**Streamlit workflow:** create staff profiles and link them to the school's department catalogue; record staff attendance and clock-out; submit leave requests and review them; create payroll periods and payslips; submit payroll for review, approve it with a different authorised account, and record the paid workflow state.

**Lifecycle and safeguards:**
- Staff employee numbers are unique within a school; department links are school-scoped.
- Attendance clock-out is an explicit action.
- Overlapping pending/approved leave requests for the same staff member are rejected.
- Payroll periods cannot overlap.
- Net pay is calculated server-side as base pay plus allowances minus deductions. Negative components and deductions above gross pay are rejected.
- Payslips can only be added while a payroll run is draft.
- Payroll approval requires a different authorised account from the submitter and at least one valid payslip.

**Important endpoints:** `/api/staff/`, `staff-attendance/`, `leave-requests/`, `payroll-runs/`, `payslips/`; actions `staff-attendance/{id}/clock_out/`, `leave-requests/{id}/review/`, and `payroll-runs/{id}/transition/`.

**Boundary:** marking a payroll run as paid records an authorised workflow status; it does not initiate or verify a bank transfer, tax filing or statutory payroll settlement.

## 4. Facilities

**Relational records:** `FacilityBuilding`, `FacilitySpace`, `FacilityAsset`, `MaintenanceWorkOrder`, `FacilityInspection`.

**Streamlit workflow:** register buildings and campus spaces; catalogue assets by space; create maintenance work orders with priority, assignee and target date; move work orders through open, in-progress, blocked, completed or cancelled states; schedule inspections and record passed/action-required outcomes. Audit history is available for each work order and inspection.

**Lifecycle and safeguards:**
- Buildings, spaces, assets, assignees and inspectors must belong to the active school/campus.
- Work-order transitions are server-validated; completed orders receive a completion timestamp.
- Inspection completion requires an explicit outcome and records the completion date.
- Due-soon inspections and high/urgent open or blocked work orders are surfaced for attention.

**Important endpoints:** `facility-buildings/`, `facility-spaces/`, `facility-assets/`, `maintenance-work-orders/`, `facility-inspections/`; work-order action `{id}/transition/`; inspection queue `facility-inspections/due_soon/` and action `{id}/complete/`.

## 5. Inventory

**Relational records:** `InventoryItem`, `InventoryMovement`.

**Streamlit workflow:** maintain an item catalogue with SKU, unit and reorder threshold; record received, issued and adjustment movements; review stock-on-hand totals and low-stock items; export the filtered register and stock summary.

**Lifecycle and safeguards:**
- Stock movements are append-only. Existing ledger rows cannot be edited or deleted; corrections are new movements.
- Quantity must be positive and unit cost cannot be negative.
- Issuing stock or making a downward adjustment cannot take the balance below zero.
- Stock-on-hand is calculated from the movement ledger, including adjustment direction.
- Procurement goods receipts create linked received movements automatically.

**Important endpoints:** `inventory-items/`, `inventory-movements/`.

## 6. Procurement

**Relational records:** `Supplier`, `PurchaseRequest`, `PurchaseOrder`, `PurchaseOrderLine`, `GoodsReceipt`, `GoodsReceiptLine`.

**Streamlit workflow:** register suppliers; create department purchase requests; submit and approve/reject requests; create a purchase order and its first line atomically from an approved request; issue the order; record goods received against an outstanding order line; review receipts and their linked inventory movements.

**Lifecycle and safeguards:**
- Only draft requests can be submitted; only submitted requests can be approved or rejected by a different authorised account from the submitter.
- A purchase order created from the Streamlit workflow must reference an approved purchase request.
- The order and first line are created in one database transaction. Invalid line data rolls back the order.
- An order must be issued before goods can be received.
- Receiving validates the order-line relationship and outstanding quantity, then atomically creates receipt lines, updates received quantities and posts inventory movements.
- Over-receipt is rejected and cannot partially post stock.

**Important endpoints:** `suppliers/`, `purchase-requests/`, `purchase-orders/`, `purchase-order-lines/`, `goods-receipts/`, `goods-receipt-lines/`; actions `purchase-requests/{id}/submit/`, `review/`, `purchase-orders/create_with_lines/`, `{id}/issue/` and `{id}/receive/`.

**Boundary:** supplier payments, bank reconciliation, tax calculation and external accounting integrations are not implemented.

## 7. Visitor Management

**Relational records:** `VisitorProfile`, `VisitorVisit`.

**Streamlit workflow:** register visitor profiles; schedule visits with a staff host and retention end date; check visitors in and out; review who is currently on campus; anonymise visitor personal information when retention has expired.

**Lifecycle and safeguards:**
- A visit must be linked to a visitor and a staff host.
- Only scheduled visits can check in; only checked-in visits can check out.
- A visitor cannot have two active checked-in visits at the same school.
- Anonymisation is blocked while any visit is active or any visit has not reached its retention date.
- Anonymisation clears visitor contact/organisation fields and records an audit event.

**Important endpoints:** `visitor-profiles/`, `visitor-visits/`; actions `visitor-visits/{id}/check_in/`, `check_out/`, and `visitor-profiles/{id}/anonymise/`.

**Boundary:** visitor registration is not identity verification, background screening or access-control hardware integration.

## Verification and release gates

The GitHub Actions workflow runs the Streamlit AppTest navigation suite, compilation, deployment configuration checks, Django system checks, migration consistency checks, migrations and backend API tests. The specialist domain migration files are committed in the branch and must remain consistent with the models.

Before production use, the institution must approve hosting and data location, privacy notices and retention, role/campus access policy, secrets management, database backups and restore tests, monitoring, incident response, email delivery and a security review. The public Streamlit deployment must also receive a real desktop/mobile smoke test after merge; CI does not prove that a hosted browser session, remote API or production database is working. Use fictional data in public previews until these gates are satisfied.
