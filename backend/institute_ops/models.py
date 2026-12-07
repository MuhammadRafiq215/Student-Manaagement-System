"""Structured, school-scoped models for institute operations."""

import uuid
from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone


class DomainEntity(models.Model):
    """Shared school, campus, reference and lifecycle metadata for operational entities."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    school = models.ForeignKey("core.School", on_delete=models.PROTECT)
    campus = models.ForeignKey("core.Campus", null=True, blank=True, on_delete=models.PROTECT)
    reference = models.CharField(max_length=60, blank=True)
    status = models.CharField(max_length=24, default="active")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="+",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class LibraryBook(DomainEntity):
    title = models.CharField(max_length=220)
    author = models.CharField(max_length=180, blank=True)
    isbn = models.CharField(max_length=20, blank=True)
    subject = models.CharField(max_length=100, blank=True)
    publisher = models.CharField(max_length=160, blank=True)
    edition = models.CharField(max_length=60, blank=True)
    published_year = models.PositiveSmallIntegerField(null=True, blank=True)

    class Meta:
        ordering = ["title"]
        constraints = [
            models.UniqueConstraint(fields=["school", "reference"], condition=~Q(reference=""), name="ops_library_book_ref_uniq"),
        ]


class LibraryCopy(DomainEntity):
    class Condition(models.TextChoices):
        GOOD = "good", "Good"
        FAIR = "fair", "Fair"
        DAMAGED = "damaged", "Damaged"

    book = models.ForeignKey(LibraryBook, on_delete=models.PROTECT, related_name="copies")
    barcode = models.CharField(max_length=80)
    shelf_location = models.CharField(max_length=100, blank=True)
    condition = models.CharField(max_length=12, choices=Condition.choices, default=Condition.GOOD)
    last_verified_on = models.DateField(null=True, blank=True)
    verified_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    status = models.CharField(max_length=16, choices=[
        ("available", "Available"), ("reserved", "Reserved"), ("on_loan", "On loan"),
        ("repair", "Under repair"), ("lost", "Lost"), ("withdrawn", "Withdrawn"),
    ], default="available")

    class Meta:
        ordering = ["barcode"]
        constraints = [
            models.UniqueConstraint(fields=["school", "barcode"], name="ops_library_copy_barcode_uniq"),
        ]


class LibraryLoan(DomainEntity):
    status = models.CharField(max_length=12, choices=[("open", "Open"), ("returned", "Returned"), ("lost", "Lost")], default="open")
    copy = models.ForeignKey(LibraryCopy, on_delete=models.PROTECT, related_name="loans")
    student = models.ForeignKey("core.Student", null=True, blank=True, on_delete=models.PROTECT, related_name="library_loans")
    borrower_name = models.CharField(max_length=180, blank=True)
    issued_on = models.DateField(default=timezone.localdate)
    due_on = models.DateField()
    returned_on = models.DateField(null=True, blank=True)
    renewal_count = models.PositiveSmallIntegerField(default=0)
    renewed_at = models.DateTimeField(null=True, blank=True)
    issued_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    returned_to = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")

    class Meta:
        ordering = ["due_on"]
        constraints = [
            models.UniqueConstraint(fields=["copy"], condition=Q(status="open"), name="ops_library_one_open_loan_per_copy"),
            models.CheckConstraint(condition=Q(due_on__gte=models.F("issued_on")), name="ops_library_loan_due_after_issue"),
        ]


class LibraryReservation(DomainEntity):
    status = models.CharField(max_length=12, choices=[("pending", "Pending"), ("ready", "Ready for collection"), ("fulfilled", "Fulfilled"), ("cancelled", "Cancelled"), ("expired", "Expired")], default="pending")
    book = models.ForeignKey(LibraryBook, on_delete=models.PROTECT, related_name="reservations")
    copy = models.ForeignKey(LibraryCopy, null=True, blank=True, on_delete=models.PROTECT, related_name="reservations")
    student = models.ForeignKey("core.Student", on_delete=models.PROTECT, related_name="library_reservations")
    requested_on = models.DateField(default=timezone.localdate)
    expires_on = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ["requested_on"]
        constraints = [
            models.UniqueConstraint(
                fields=["book", "student"],
                condition=Q(status__in=["pending", "ready"]),
                name="ops_library_one_active_reservation",
            ),
        ]


class TransportVehicle(DomainEntity):
    registration = models.CharField(max_length=40)
    vehicle_type = models.CharField(max_length=40, default="bus")
    make_model = models.CharField(max_length=120, blank=True)
    capacity = models.PositiveSmallIntegerField()
    insurance_expires_on = models.DateField(null=True, blank=True)
    inspection_due_on = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ["registration"]
        constraints = [models.UniqueConstraint(fields=["school", "registration"], name="ops_transport_vehicle_reg_uniq")]


class TransportDriver(DomainEntity):
    staff = models.ForeignKey("core.StaffProfile", on_delete=models.PROTECT, related_name="transport_driver_profiles")
    licence_reference = models.CharField(max_length=80)
    licence_expires_on = models.DateField(null=True, blank=True)
    contact_phone = models.CharField(max_length=40, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["school", "staff"], name="ops_transport_driver_staff_uniq")]


class TransportRoute(DomainEntity):
    name = models.CharField(max_length=140)
    code = models.CharField(max_length=40)
    vehicle = models.ForeignKey(TransportVehicle, null=True, blank=True, on_delete=models.PROTECT, related_name="routes")
    driver = models.ForeignKey("core.StaffProfile", null=True, blank=True, on_delete=models.PROTECT, related_name="transport_routes")
    starts_at = models.TimeField(null=True, blank=True)
    ends_at = models.TimeField(null=True, blank=True)
    capacity_override = models.PositiveSmallIntegerField(null=True, blank=True)

    class Meta:
        ordering = ["name"]
        constraints = [models.UniqueConstraint(fields=["school", "code"], name="ops_transport_route_code_uniq")]


class TransportStop(DomainEntity):
    route = models.ForeignKey(TransportRoute, on_delete=models.CASCADE, related_name="stops")
    name = models.CharField(max_length=140)
    sequence = models.PositiveSmallIntegerField()
    address = models.CharField(max_length=240, blank=True)
    pickup_time = models.TimeField(null=True, blank=True)

    class Meta:
        ordering = ["route", "sequence"]
        constraints = [models.UniqueConstraint(fields=["route", "sequence"], name="ops_transport_stop_order_uniq")]


class TransportAllocation(DomainEntity):
    status = models.CharField(max_length=12, choices=[("active", "Active"), ("suspended", "Suspended"), ("ended", "Ended")], default="active")
    route = models.ForeignKey(TransportRoute, on_delete=models.PROTECT, related_name="allocations")
    student = models.ForeignKey("core.Student", on_delete=models.PROTECT, related_name="transport_allocations")
    pickup_stop = models.ForeignKey(TransportStop, null=True, blank=True, on_delete=models.PROTECT, related_name="allocations")
    starts_on = models.DateField()
    ends_on = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ["route", "student"]
        constraints = [
            models.UniqueConstraint(fields=["school", "student"], condition=Q(status="active"), name="ops_transport_one_active_student_allocation"),
            models.CheckConstraint(condition=Q(ends_on__isnull=True) | Q(ends_on__gte=models.F("starts_on")), name="ops_transport_allocation_dates_valid"),
        ]


class TransportInspection(DomainEntity):
    vehicle = models.ForeignKey(TransportVehicle, on_delete=models.PROTECT, related_name="inspections")
    inspected_on = models.DateField()
    next_due_on = models.DateField(null=True, blank=True)
    outcome = models.CharField(max_length=16, choices=[("pass", "Passed"), ("repair", "Repair required"), ("fail", "Failed")])
    notes = models.TextField(blank=True)
    inspector = models.ForeignKey("core.StaffProfile", null=True, blank=True, on_delete=models.PROTECT, related_name="vehicle_inspections")

    class Meta:
        ordering = ["-inspected_on"]


class StaffAttendance(DomainEntity):
    staff = models.ForeignKey("core.StaffProfile", on_delete=models.PROTECT, related_name="attendance_entries")
    attendance_date = models.DateField()
    attendance_status = models.CharField(max_length=12, choices=[
        ("present", "Present"), ("late", "Late"), ("absent", "Absent"),
        ("excused", "Excused"), ("remote", "Remote"),
    ])
    check_in = models.TimeField(null=True, blank=True)
    check_out = models.TimeField(null=True, blank=True)
    note = models.CharField(max_length=240, blank=True)

    class Meta:
        ordering = ["-attendance_date"]
        constraints = [
            models.UniqueConstraint(fields=["school", "staff", "attendance_date"], name="ops_staff_attendance_day_uniq"),
            models.CheckConstraint(condition=Q(check_out__isnull=True) | Q(check_in__isnull=True) | Q(check_out__gte=models.F("check_in")), name="ops_staff_attendance_times_valid"),
        ]


class LeaveRequest(DomainEntity):
    status = models.CharField(max_length=12, choices=[("pending", "Pending"), ("approved", "Approved"), ("rejected", "Rejected"), ("cancelled", "Cancelled")], default="pending")
    staff = models.ForeignKey("core.StaffProfile", on_delete=models.PROTECT, related_name="leave_requests")
    leave_type = models.CharField(max_length=40)
    starts_on = models.DateField()
    ends_on = models.DateField()
    reason = models.TextField(blank=True)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    reviewed_at = models.DateTimeField(null=True, blank=True)
    decision_note = models.CharField(max_length=500, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(condition=Q(ends_on__gte=models.F("starts_on")), name="ops_leave_dates_valid"),
        ]


class PayrollRun(DomainEntity):
    status = models.CharField(max_length=12, choices=[("draft", "Draft"), ("submitted", "Submitted"), ("approved", "Approved"), ("paid", "Paid")], default="draft")
    period_starts_on = models.DateField()
    period_ends_on = models.DateField()
    submitted_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    submitted_at = models.DateTimeField(null=True, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    paid_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-period_starts_on"]
        constraints = [
            models.UniqueConstraint(fields=["school", "period_starts_on", "period_ends_on"], name="ops_payroll_period_uniq"),
            models.CheckConstraint(condition=Q(period_ends_on__gte=models.F("period_starts_on")), name="ops_payroll_dates_valid"),
        ]


class Payslip(DomainEntity):
    payroll_run = models.ForeignKey(PayrollRun, on_delete=models.PROTECT, related_name="payslips")
    staff = models.ForeignKey("core.StaffProfile", on_delete=models.PROTECT, related_name="payslips")
    base_pay = models.DecimalField(max_digits=12, decimal_places=2)
    allowances = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    deductions = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    net_pay = models.DecimalField(max_digits=12, decimal_places=2)

    class Meta:
        ordering = ["staff__full_name"]
        constraints = [
            models.UniqueConstraint(fields=["payroll_run", "staff"], name="ops_payslip_staff_run_uniq"),
            models.CheckConstraint(condition=Q(base_pay__gte=0) & Q(allowances__gte=0) & Q(deductions__gte=0) & Q(net_pay__gte=0), name="ops_payslip_nonnegative_amounts"),
        ]


class FacilityBuilding(DomainEntity):
    code = models.CharField(max_length=40)
    name = models.CharField(max_length=140)
    address = models.CharField(max_length=300, blank=True)

    class Meta:
        ordering = ["name"]
        constraints = [models.UniqueConstraint(fields=["school", "code"], name="ops_facility_building_code_uniq")]


class FacilitySpace(DomainEntity):
    code = models.CharField(max_length=40)
    name = models.CharField(max_length=140)
    building = models.CharField(max_length=120, blank=True)
    building_record = models.ForeignKey(FacilityBuilding, null=True, blank=True, on_delete=models.PROTECT, related_name="spaces")
    space_type = models.CharField(max_length=40, default="classroom")
    capacity = models.PositiveSmallIntegerField(null=True, blank=True)

    class Meta:
        ordering = ["building", "name"]
        constraints = [models.UniqueConstraint(fields=["school", "code"], name="ops_facility_space_code_uniq")]


class MaintenanceWorkOrder(DomainEntity):
    status = models.CharField(max_length=16, choices=[("open", "Open"), ("in_progress", "In progress"), ("blocked", "Blocked"), ("completed", "Completed"), ("cancelled", "Cancelled")], default="open")

    class Priority(models.TextChoices):
        LOW = "low", "Low"
        NORMAL = "normal", "Normal"
        HIGH = "high", "High"
        URGENT = "urgent", "Urgent"

    space = models.ForeignKey(FacilitySpace, null=True, blank=True, on_delete=models.PROTECT, related_name="work_orders")
    requested_by = models.ForeignKey("core.StaffProfile", null=True, blank=True, on_delete=models.PROTECT, related_name="requested_work_orders")
    assigned_to = models.ForeignKey("core.StaffProfile", null=True, blank=True, on_delete=models.PROTECT, related_name="assigned_work_orders")
    title = models.CharField(max_length=180)
    description = models.TextField(blank=True)
    priority = models.CharField(max_length=12, choices=Priority.choices, default=Priority.NORMAL)
    due_on = models.DateField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]


class FacilityAsset(DomainEntity):
    asset_tag = models.CharField(max_length=60)
    name = models.CharField(max_length=180)
    space = models.ForeignKey(FacilitySpace, null=True, blank=True, on_delete=models.PROTECT, related_name="assets")
    serial_number = models.CharField(max_length=100, blank=True)
    condition = models.CharField(max_length=16, choices=[("good", "Good"), ("fair", "Fair"), ("needs_repair", "Needs repair"), ("retired", "Retired")], default="good")
    purchased_on = models.DateField(null=True, blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["name"]
        constraints = [models.UniqueConstraint(fields=["school", "asset_tag"], name="ops_facility_asset_tag_uniq")]


class FacilityInspection(DomainEntity):
    space = models.ForeignKey(FacilitySpace, on_delete=models.PROTECT, related_name="inspections")
    inspector = models.ForeignKey("core.StaffProfile", null=True, blank=True, on_delete=models.PROTECT, related_name="facility_inspections")
    scheduled_on = models.DateField()
    completed_on = models.DateField(null=True, blank=True)
    outcome = models.CharField(max_length=20, choices=[("pending", "Pending"), ("passed", "Passed"), ("action_required", "Action required")], default="pending")
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["scheduled_on"]


class InventoryItem(DomainEntity):
    sku = models.CharField(max_length=60)
    name = models.CharField(max_length=180)
    category = models.CharField(max_length=80, blank=True)
    unit = models.CharField(max_length=24, default="each")
    reorder_level = models.DecimalField(max_digits=12, decimal_places=3, default=0)
    unit_cost = models.DecimalField(max_digits=12, decimal_places=2, default=0)

    class Meta:
        ordering = ["name"]
        constraints = [models.UniqueConstraint(fields=["school", "sku"], name="ops_inventory_sku_uniq")]


class InventoryMovement(DomainEntity):
    item = models.ForeignKey(InventoryItem, on_delete=models.PROTECT, related_name="movements")
    movement_type = models.CharField(max_length=12, choices=[("received", "Received"), ("issued", "Issued"), ("adjustment", "Adjustment")])
    quantity = models.DecimalField(max_digits=12, decimal_places=3)
    unit_cost = models.DecimalField(max_digits=12, decimal_places=2, default=0)
    adjustment_direction = models.CharField(max_length=8, choices=[("increase", "Increase"), ("decrease", "Decrease")], default="increase")
    notes = models.CharField(max_length=500, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [models.CheckConstraint(condition=Q(quantity__gt=0), name="ops_inventory_movement_positive_qty")]


class Supplier(DomainEntity):
    code = models.CharField(max_length=40)
    name = models.CharField(max_length=180)
    contact_name = models.CharField(max_length=140, blank=True)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=40, blank=True)
    address = models.CharField(max_length=300, blank=True)

    class Meta:
        ordering = ["name"]
        constraints = [models.UniqueConstraint(fields=["school", "code"], name="ops_supplier_code_uniq")]


class PurchaseRequest(DomainEntity):
    status = models.CharField(max_length=16, choices=[("draft", "Draft"), ("submitted", "Submitted"), ("approved", "Approved"), ("rejected", "Rejected"), ("ordered", "Ordered"), ("cancelled", "Cancelled")], default="draft")
    requested_by = models.ForeignKey("core.StaffProfile", on_delete=models.PROTECT, related_name="purchase_requests")
    department = models.ForeignKey("core.Department", null=True, blank=True, on_delete=models.PROTECT, related_name="purchase_requests")
    title = models.CharField(max_length=180)
    justification = models.TextField()
    needed_by = models.DateField(null=True, blank=True)
    submitted_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    submitted_at = models.DateTimeField(null=True, blank=True)
    reviewed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    reviewed_at = models.DateTimeField(null=True, blank=True)
    decision_note = models.CharField(max_length=500, blank=True)

    class Meta:
        ordering = ["-created_at"]


class PurchaseOrder(DomainEntity):
    status = models.CharField(max_length=20, choices=[("draft", "Draft"), ("issued", "Issued"), ("partially_received", "Partially received"), ("received", "Received"), ("cancelled", "Cancelled")], default="draft")
    supplier = models.ForeignKey(Supplier, on_delete=models.PROTECT, related_name="purchase_orders")
    purchase_request = models.ForeignKey(PurchaseRequest, null=True, blank=True, on_delete=models.PROTECT, related_name="purchase_orders")
    ordered_on = models.DateField(default=timezone.localdate)
    expected_on = models.DateField(null=True, blank=True)
    subtotal = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    issued_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-ordered_on"]
        constraints = [models.UniqueConstraint(fields=["school", "reference"], condition=~Q(reference=""), name="ops_purchase_order_ref_uniq")]


class PurchaseOrderLine(DomainEntity):
    purchase_order = models.ForeignKey(PurchaseOrder, on_delete=models.CASCADE, related_name="lines")
    item = models.ForeignKey(InventoryItem, null=True, blank=True, on_delete=models.PROTECT, related_name="purchase_order_lines")
    description = models.CharField(max_length=220)
    quantity = models.DecimalField(max_digits=12, decimal_places=3)
    unit_price = models.DecimalField(max_digits=12, decimal_places=2)
    received_quantity = models.DecimalField(max_digits=12, decimal_places=3, default=0)

    class Meta:
        ordering = ["created_at"]
        constraints = [
            models.CheckConstraint(condition=Q(quantity__gt=0), name="ops_po_line_positive_qty"),
            models.CheckConstraint(condition=Q(unit_price__gte=0), name="ops_po_line_nonnegative_price"),
            models.CheckConstraint(condition=Q(received_quantity__gte=0) & Q(received_quantity__lte=models.F("quantity")), name="ops_po_line_received_within_ordered"),
        ]


class GoodsReceipt(DomainEntity):
    purchase_order = models.ForeignKey(PurchaseOrder, on_delete=models.PROTECT, related_name="receipts")
    received_on = models.DateField(default=timezone.localdate)
    delivery_note = models.CharField(max_length=100, blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-received_on"]


class GoodsReceiptLine(DomainEntity):
    receipt = models.ForeignKey(GoodsReceipt, on_delete=models.CASCADE, related_name="lines")
    purchase_order_line = models.ForeignKey(PurchaseOrderLine, on_delete=models.PROTECT, related_name="receipt_lines")
    quantity_received = models.DecimalField(max_digits=12, decimal_places=3)

    class Meta:
        constraints = [models.CheckConstraint(condition=Q(quantity_received__gt=0), name="ops_receipt_line_positive_qty")]


class VisitorProfile(DomainEntity):
    full_name = models.CharField(max_length=180)
    anonymised_at = models.DateTimeField(null=True, blank=True)
    phone = models.CharField(max_length=40, blank=True)
    email = models.EmailField(blank=True)
    organisation = models.CharField(max_length=160, blank=True)

    class Meta:
        ordering = ["full_name"]


class VisitorVisit(DomainEntity):
    status = models.CharField(max_length=16, choices=[("scheduled", "Scheduled"), ("checked_in", "Checked in"), ("checked_out", "Checked out"), ("cancelled", "Cancelled")], default="scheduled")
    visitor = models.ForeignKey(VisitorProfile, on_delete=models.PROTECT, related_name="visits")
    host = models.ForeignKey("core.StaffProfile", null=True, blank=True, on_delete=models.PROTECT, related_name="hosted_visits")
    purpose = models.CharField(max_length=220)
    scheduled_for = models.DateTimeField(null=True, blank=True)
    checked_in_at = models.DateTimeField(null=True, blank=True)
    checked_out_at = models.DateTimeField(null=True, blank=True)
    badge_reference = models.CharField(max_length=60, blank=True)
    retention_until = models.DateField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.CheckConstraint(condition=Q(checked_out_at__isnull=True) | Q(checked_in_at__isnull=False), name="ops_visit_checkout_requires_checkin"),
        ]
