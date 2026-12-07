from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase

from core.models import AuditEvent, Campus, School, SchoolMembership, StaffProfile, Student
from institute_ops.models import (
    FacilityAsset, FacilityBuilding, FacilityInspection, FacilitySpace,
    InventoryItem, InventoryMovement, LeaveRequest, LibraryBook, LibraryCopy,
    LibraryLoan, MaintenanceWorkOrder, PayrollRun, Payslip, PurchaseOrder,
    PurchaseOrderLine, PurchaseRequest, StaffAttendance, Supplier,
    TransportAllocation, TransportDriver, TransportInspection, TransportRoute,
    TransportVehicle, VisitorProfile, VisitorVisit,
)

User = get_user_model()
BASE = "/api/institute-operations/"


class InstituteOperationsAPITests(APITestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username="ops-owner", password="test-password-123")
        self.approver = User.objects.create_user(username="ops-approver", password="test-password-123")
        self.teacher = User.objects.create_user(username="ops-teacher", password="test-password-123")
        self.school = School.objects.create(name="Operations Academy", slug="operations-academy")
        self.other_school = School.objects.create(name="Other Academy", slug="other-academy")
        self.campus = Campus.objects.create(
            school=self.school, name="Central Campus", code="CENTRAL", is_main=True
        )
        SchoolMembership.objects.create(
            user=self.owner, school=self.school, role="owner", campus=self.campus
        )
        SchoolMembership.objects.create(
            user=self.approver, school=self.school, role="admin", campus=self.campus
        )
        SchoolMembership.objects.create(
            user=self.teacher, school=self.school, role="teacher", campus=self.campus
        )
        self.student = Student.objects.create(
            school=self.school, admission_number="OPS-001",
            first_name="Amina", last_name="Example",
        )
        self.staff = StaffProfile.objects.create(
            school=self.school, employee_number="EMP-OPS-001",
            full_name="Example Staff Member", job_title="Operations Officer",
            campus=self.campus,
        )
        self.headers = {"HTTP_X_SCHOOL_ID": str(self.school.pk)}
        self.client.force_authenticate(user=self.owner)

    def post(self, endpoint, data, **headers):
        return self.client.post(BASE + endpoint + "/", data, format="json", **(headers or self.headers))

    def test_library_catalogue_copy_issue_and_return_lifecycle(self):
        book = self.post("library-books", {
            "reference": "BOOK-001", "title": "Practical Biology", "author": "A. Author",
        })
        self.assertEqual(book.status_code, 201, book.data)
        copy = self.post("library-copies", {
            "book": book.data["id"], "barcode": "COPY-001", "shelf_location": "SCI-A1",
        })
        self.assertEqual(copy.status_code, 201, copy.data)
        verified = self.client.post(
            BASE + f"library-copies/{copy.data['id']}/verify/",
            {}, format="json", **self.headers,
        )
        self.assertEqual(verified.status_code, 200, verified.data)
        self.assertEqual(verified.data["last_verified_on"], date.today().isoformat())
        loan = self.post("library-loans", {
            "copy": copy.data["id"], "student": str(self.student.pk),
            "due_on": (date.today() + timedelta(days=14)).isoformat(),
        })
        self.assertEqual(loan.status_code, 201, loan.data)
        unavailable = self.post("library-loans", {
            "copy": copy.data["id"], "student": str(self.student.pk),
            "due_on": (date.today() + timedelta(days=14)).isoformat(),
        })
        self.assertEqual(unavailable.status_code, 400)
        returned = self.client.post(
            BASE + f"library-loans/{loan.data['id']}/return/",
            {}, format="json", **self.headers,
        )
        self.assertEqual(returned.status_code, 200, returned.data)
        from .models import LibraryCopy
        copy_record = LibraryCopy.objects.get(pk=copy.data["id"])
        self.assertEqual(copy_record.status, "available")
        self.assertEqual(returned.data["status"], "returned")
        repair = self.client.post(
            BASE + f"library-copies/{copy.data['id']}/send_to_repair/",
            {}, format="json", **self.headers,
        )
        self.assertEqual(repair.status_code, 200, repair.data)
        self.assertEqual(repair.data["status"], "repair")
        restored = self.client.post(
            BASE + f"library-copies/{copy.data['id']}/restore_available/",
            {}, format="json", **self.headers,
        )
        self.assertEqual(restored.status_code, 200, restored.data)
        lost = self.client.post(
            BASE + f"library-copies/{copy.data['id']}/mark_lost/",
            {}, format="json", **self.headers,
        )
        self.assertEqual(lost.status_code, 200, lost.data)
        self.assertEqual(lost.data["status"], "lost")

    def test_library_catalogue_and_physical_copies_are_created_atomically(self):
        from .models import LibraryBook

        existing = self.post("library-books", {
            "reference": "BOOK-EXISTING", "title": "Existing title",
        })
        self.assertEqual(existing.status_code, 201, existing.data)
        self.post("library-copies", {
            "book": existing.data["id"], "barcode": "ROLLBACK-001",
        })

        rejected = self.client.post(
            BASE + "library-books/create_with_copies/",
            {
                "book": {"reference": "ROLLBACK-BOOK", "title": "Must roll back"},
                "copy_count": 2, "barcode_prefix": "ROLLBACK",
            },
            format="json", **self.headers,
        )
        self.assertEqual(rejected.status_code, 400)
        self.assertFalse(LibraryBook.objects.filter(
            school=self.school, reference="ROLLBACK-BOOK"
        ).exists())

        created = self.client.post(
            BASE + "library-books/create_with_copies/",
            {
                "book": {"reference": "BULK-BOOK", "title": "Atomic Catalogue"},
                "copy_count": 2, "barcode_prefix": "BULK-BOOK",
            },
            format="json", **self.headers,
        )
        self.assertEqual(created.status_code, 201, created.data)
        self.assertEqual(len(created.data["copies"]), 2)
        self.assertEqual(
            [item["barcode"] for item in created.data["copies"]],
            ["BULK-BOOK-001", "BULK-BOOK-002"],
        )

    def test_library_renewal_limit_and_active_reservation_priority(self):
        book = self.post("library-books", {
            "reference": "BOOK-RENEW-01", "title": "Renewal Policy",
        })
        copy = self.post("library-copies", {
            "book": book.data["id"], "barcode": "COPY-RENEW-01",
        })
        self.post("library-copies", {
            "book": book.data["id"], "barcode": "COPY-RENEW-02",
        })
        second_student = Student.objects.create(
            school=self.school, admission_number="OPS-RENEW-02",
            first_name="Sara", last_name="Example",
        )
        reservation = self.post("library-reservations", {
            "book": book.data["id"], "student": str(second_student.pk),
        })
        self.assertEqual(reservation.status_code, 201, reservation.data)
        loan = self.post("library-loans", {
            "copy": copy.data["id"], "student": str(self.student.pk),
            "due_on": (date.today() + timedelta(days=7)).isoformat(),
        })
        self.assertEqual(loan.status_code, 201, loan.data)
        allocated = self.client.post(
            BASE + f"library-reservations/{reservation.data['id']}/fulfil/",
            {}, format="json", **self.headers,
        )
        self.assertEqual(allocated.status_code, 200, allocated.data)
        self.assertEqual(allocated.data["status"], "ready")
        blocked = self.client.post(
            BASE + f"library-loans/{loan.data['id']}/renew/",
            {}, format="json", **self.headers,
        )
        self.assertEqual(blocked.status_code, 400)

        second_book = self.post("library-books", {
            "reference": "BOOK-RENEW-02", "title": "Renewal Limit",
        })
        second_copy = self.post("library-copies", {
            "book": second_book.data["id"], "barcode": "COPY-RENEW-LIMIT-02",
        })
        second_loan = self.post("library-loans", {
            "copy": second_copy.data["id"], "student": str(self.student.pk),
            "due_on": (date.today() + timedelta(days=7)).isoformat(),
        })
        original_due = date.fromisoformat(second_loan.data["due_on"])
        first = self.client.post(
            BASE + f"library-loans/{second_loan.data['id']}/renew/",
            {}, format="json", **self.headers,
        )
        self.assertEqual(first.status_code, 200, first.data)
        self.assertEqual(first.data["renewal_count"], 1)
        self.assertEqual(date.fromisoformat(first.data["due_on"]), original_due + timedelta(days=14))
        second = self.client.post(
            BASE + f"library-loans/{second_loan.data['id']}/renew/",
            {}, format="json", **self.headers,
        )
        self.assertEqual(second.status_code, 200, second.data)
        self.assertEqual(second.data["renewal_count"], 2)
        third = self.client.post(
            BASE + f"library-loans/{second_loan.data['id']}/renew/",
            {}, format="json", **self.headers,
        )
        self.assertEqual(third.status_code, 400)

    def test_library_reservation_queue_is_fifo_and_issue_completes_circulation(self):
        book = self.post("library-books", {
            "reference": "BOOK-QUEUE-01", "title": "Queue Priority",
        })
        first_copy = self.post("library-copies", {
            "book": book.data["id"], "barcode": "QUEUE-COPY-01",
        })
        self.post("library-copies", {
            "book": book.data["id"], "barcode": "QUEUE-COPY-02",
        })
        second_student = Student.objects.create(
            school=self.school, admission_number="OPS-QUEUE-02",
            first_name="Sara", last_name="Example",
        )
        first = self.post("library-reservations", {
            "book": book.data["id"], "student": str(self.student.pk),
            "requested_on": (date.today() - timedelta(days=1)).isoformat(),
        })
        second = self.post("library-reservations", {
            "book": book.data["id"], "student": str(second_student.pk),
            "requested_on": (date.today() - timedelta(days=2)).isoformat(),
        })
        self.assertEqual(first.status_code, 201, first.data)
        self.assertEqual(second.status_code, 201, second.data)

        skipped = self.client.post(
            BASE + f"library-reservations/{second.data['id']}/fulfil/",
            {}, format="json", **self.headers,
        )
        self.assertEqual(skipped.status_code, 400)

        allocated = self.client.post(
            BASE + f"library-reservations/{first.data['id']}/fulfil/",
            {}, format="json", **self.headers,
        )
        self.assertEqual(allocated.status_code, 200, allocated.data)
        self.assertEqual(allocated.data["status"], "ready")
        self.assertEqual(str(allocated.data["copy"]), first_copy.data["id"])

        duplicate_active = self.post("library-reservations", {
            "book": book.data["id"], "student": str(self.student.pk),
        })
        self.assertEqual(duplicate_active.status_code, 400)

        issued = self.client.post(
            BASE + f"library-reservations/{first.data['id']}/issue/",
            {}, format="json", **self.headers,
        )
        self.assertEqual(issued.status_code, 200, issued.data)
        self.assertEqual(issued.data["reservation"]["status"], "fulfilled")
        self.assertEqual(str(issued.data["loan"]["student"]), str(self.student.pk))
        self.assertEqual(issued.data["loan"]["status"], "open")

    def test_cancelling_ready_library_reservation_reassigns_copy_to_next_student(self):
        book = self.post("library-books", {
            "reference": "BOOK-CANCEL-01", "title": "Reservation Cancellation",
        })
        copy = self.post("library-copies", {
            "book": book.data["id"], "barcode": "CANCEL-COPY-01",
        })
        second_student = Student.objects.create(
            school=self.school, admission_number="OPS-CANCEL-02",
            first_name="Ali", last_name="Example",
        )
        first = self.post("library-reservations", {
            "book": book.data["id"], "student": str(self.student.pk),
            "requested_on": (date.today() - timedelta(days=2)).isoformat(),
        })
        second = self.post("library-reservations", {
            "book": book.data["id"], "student": str(second_student.pk),
            "requested_on": (date.today() - timedelta(days=1)).isoformat(),
        })
        self.assertEqual(first.status_code, 201, first.data)
        self.assertEqual(second.status_code, 201, second.data)
        allocated = self.client.post(
            BASE + f"library-reservations/{first.data['id']}/fulfil/",
            {}, format="json", **self.headers,
        )
        self.assertEqual(allocated.status_code, 200, allocated.data)

        cancelled = self.client.post(
            BASE + f"library-reservations/{first.data['id']}/cancel/",
            {}, format="json", **self.headers,
        )
        self.assertEqual(cancelled.status_code, 200, cancelled.data)
        self.assertEqual(cancelled.data["status"], "cancelled")
        next_in_queue = self.client.get(
            BASE + f"library-reservations/{second.data['id']}/",
            **self.headers,
        )
        self.assertEqual(next_in_queue.status_code, 200, next_in_queue.data)
        self.assertEqual(next_in_queue.data["status"], "ready")
        self.assertEqual(str(next_in_queue.data["copy"]), copy.data["id"])

    def test_expired_ready_reservation_releases_copy_to_next_student(self):
        book = self.post("library-books", {
            "reference": "BOOK-EXPIRY-01", "title": "Reservation Expiry",
        })
        copy = self.post("library-copies", {
            "book": book.data["id"], "barcode": "EXPIRY-COPY-01",
        })
        second_student = Student.objects.create(
            school=self.school, admission_number="OPS-EXPIRY-02",
            first_name="Noor", last_name="Example",
        )
        first = self.post("library-reservations", {
            "book": book.data["id"], "student": str(self.student.pk),
            "requested_on": (date.today() - timedelta(days=2)).isoformat(),
            "expires_on": (date.today() + timedelta(days=1)).isoformat(),
        })
        second = self.post("library-reservations", {
            "book": book.data["id"], "student": str(second_student.pk),
            "requested_on": (date.today() - timedelta(days=10)).isoformat(),
        })
        self.assertEqual(first.status_code, 201, first.data)
        self.assertEqual(second.status_code, 201, second.data)
        allocated = self.client.post(
            BASE + f"library-reservations/{first.data['id']}/fulfil/",
            {}, format="json", **self.headers,
        )
        self.assertEqual(allocated.status_code, 200, allocated.data)
        from .models import LibraryReservation
        LibraryReservation.objects.filter(pk=first.data["id"]).update(
            expires_on=date.today() - timedelta(days=1)
        )
        expired = self.client.post(
            BASE + f"library-reservations/{first.data['id']}/expire/",
            {}, format="json", **self.headers,
        )
        self.assertEqual(expired.status_code, 200, expired.data)
        self.assertEqual(expired.data["status"], "expired")
        waiting = self.client.get(
            BASE + f"library-reservations/{second.data['id']}/",
            **self.headers,
        )
        self.assertEqual(waiting.status_code, 200, waiting.data)
        self.assertEqual(waiting.data["status"], "ready")
        self.assertEqual(str(waiting.data["copy"]), copy.data["id"])

        invalid_dates = self.post("library-reservations", {
            "book": book.data["id"], "student": str(self.student.pk),
            "requested_on": date.today().isoformat(),
            "expires_on": (date.today() - timedelta(days=1)).isoformat(),
        })
        self.assertEqual(invalid_dates.status_code, 400)

    def test_returned_copy_does_not_auto_allocate_to_an_expired_pending_reservation(self):
        book = self.post("library-books", {
            "reference": "BOOK-STALE-QUEUE", "title": "Expired Queue Entry",
        })
        copy = self.post("library-copies", {
            "book": book.data["id"], "barcode": "STALE-QUEUE-COPY",
        })
        loan = self.post("library-loans", {
            "copy": copy.data["id"], "student": str(self.student.pk),
            "due_on": (date.today() + timedelta(days=7)).isoformat(),
        })
        second_student = Student.objects.create(
            school=self.school, admission_number="OPS-STALE-02",
            first_name="Mina", last_name="Example",
        )
        expired_queue_entry = self.post("library-reservations", {
            "book": book.data["id"], "student": str(second_student.pk),
            "requested_on": (date.today() - timedelta(days=10)).isoformat(),
            "expires_on": (date.today() - timedelta(days=1)).isoformat(),
        })
        self.assertEqual(expired_queue_entry.status_code, 201, expired_queue_entry.data)
        renewed = self.client.post(
            BASE + f"library-loans/{loan.data['id']}/renew/",
            {}, format="json", **self.headers,
        )
        self.assertEqual(renewed.status_code, 200, renewed.data)
        returned = self.client.post(
            BASE + f"library-loans/{loan.data['id']}/return/",
            {}, format="json", **self.headers,
        )
        self.assertEqual(returned.status_code, 200, returned.data)
        from .models import LibraryCopy, LibraryReservation
        copy_record = LibraryCopy.objects.get(pk=copy.data["id"])
        reservation_record = LibraryReservation.objects.get(pk=expired_queue_entry.data["id"])
        self.assertEqual(copy_record.status, "available")
        self.assertEqual(reservation_record.status, "pending")
        self.assertIsNone(reservation_record.copy_id)

    def test_transport_route_capacity_and_duplicate_student_protection(self):
        vehicle = self.post("transport-vehicles", {
            "registration": "BUS-OPS-01", "capacity": 1, "vehicle_type": "bus",
        })
        self.assertEqual(vehicle.status_code, 201, vehicle.data)
        route = self.post("transport-routes", {
            "name": "North Route", "code": "NORTH-01", "vehicle": vehicle.data["id"],
        })
        self.assertEqual(route.status_code, 201, route.data)
        allocation = self.post("transport-allocations", {
            "route": route.data["id"], "student": str(self.student.pk),
            "starts_on": date.today().isoformat(),
        })
        self.assertEqual(allocation.status_code, 201, allocation.data)
        second_student = Student.objects.create(
            school=self.school, admission_number="OPS-002",
            first_name="Bilal", last_name="Example",
        )
        full = self.post("transport-allocations", {
            "route": route.data["id"], "student": str(second_student.pk),
            "starts_on": date.today().isoformat(),
        })
        self.assertEqual(full.status_code, 400)

    def test_transport_route_requires_active_driver_with_unexpired_licence(self):
        vehicle = self.post("transport-vehicles", {
            "registration": "BUS-LICENCE-01", "capacity": 24,
        })
        route_data = {
            "code": "LICENCE-ROUTE", "name": "Licence Route",
            "vehicle": vehicle.data["id"], "driver": str(self.staff.pk),
        }
        without_driver_profile = self.post("transport-routes", route_data)
        self.assertEqual(without_driver_profile.status_code, 400)

        driver = self.post("transport-drivers", {
            "staff": str(self.staff.pk), "licence_reference": "LIC-EXPIRED",
            "licence_expires_on": (date.today() - timedelta(days=1)).isoformat(),
        })
        self.assertEqual(driver.status_code, 201, driver.data)
        expired = self.post("transport-routes", route_data)
        self.assertEqual(expired.status_code, 400)

        renewed = self.client.patch(
            BASE + f"transport-drivers/{driver.data['id']}/",
            {"licence_expires_on": (date.today() + timedelta(days=365)).isoformat()},
            format="json", **self.headers,
        )
        self.assertEqual(renewed.status_code, 200, renewed.data)
        route = self.post("transport-routes", route_data)
        self.assertEqual(route.status_code, 201, route.data)

    def test_leave_requests_require_a_valid_review_transition(self):
        leave = self.post("leave-requests", {
            "staff": str(self.staff.pk), "leave_type": "annual",
            "starts_on": date.today().isoformat(),
            "ends_on": (date.today() + timedelta(days=2)).isoformat(),
            "reason": "Personal leave",
        })
        self.assertEqual(leave.status_code, 201, leave.data)
        reviewed = self.client.post(
            BASE + f"leave-requests/{leave.data['id']}/review/",
            {"decision": "approved", "note": "Approved by administration."},
            format="json", **self.headers,
        )
        self.assertEqual(reviewed.status_code, 200, reviewed.data)
        self.assertEqual(reviewed.data["status"], "approved")
        repeated = self.client.post(
            BASE + f"leave-requests/{leave.data['id']}/review/",
            {"decision": "rejected"}, format="json", **self.headers,
        )
        self.assertEqual(repeated.status_code, 400)

    def test_payroll_requires_independent_approval_and_calculates_net_pay(self):
        run = self.post("payroll-runs", {
            "reference": "PAY-2026-12",
            "period_starts_on": "2026-12-01",
            "period_ends_on": "2026-12-31",
        })
        self.assertEqual(run.status_code, 201, run.data)
        payslip = self.post("payslips", {
            "payroll_run": run.data["id"], "staff": str(self.staff.pk),
            "base_pay": "100000.00", "allowances": "15000.00", "deductions": "5000.00",
        })
        self.assertEqual(payslip.status_code, 201, payslip.data)
        self.assertEqual(payslip.data["net_pay"], "110000.00")
        submit = self.client.post(
            BASE + f"payroll-runs/{run.data['id']}/transition/",
            {"action": "submit"}, format="json", **self.headers,
        )
        self.assertEqual(submit.status_code, 200)
        self.client.force_authenticate(user=self.owner)
        same_person = self.client.post(
            BASE + f"payroll-runs/{run.data['id']}/transition/",
            {"action": "approve"}, format="json", **self.headers,
        )
        self.assertEqual(same_person.status_code, 400)
        self.client.force_authenticate(user=self.approver)
        approve = self.client.post(
            BASE + f"payroll-runs/{run.data['id']}/transition/",
            {"action": "approve"}, format="json", **self.headers,
        )
        self.assertEqual(approve.status_code, 200, approve.data)
        paid = self.client.post(
            BASE + f"payroll-runs/{run.data['id']}/transition/",
            {"action": "mark_paid"}, format="json", **self.headers,
        )
        self.assertEqual(paid.status_code, 200, paid.data)
        self.assertEqual(paid.data["status"], "paid")

    def test_facilities_work_order_has_a_controlled_lifecycle(self):
        space = self.post("facility-spaces", {
            "code": "SCI-LAB-1", "name": "Science Laboratory", "capacity": 30,
        })
        self.assertEqual(space.status_code, 201, space.data)
        order = self.post("maintenance-work-orders", {
            "reference": "WO-001", "space": space.data["id"],
            "title": "Repair laboratory sink", "priority": "high",
        })
        self.assertEqual(order.status_code, 201, order.data)
        progress = self.client.post(
            BASE + f"maintenance-work-orders/{order.data['id']}/transition/",
            {"status": "in_progress"}, format="json", **self.headers,
        )
        self.assertEqual(progress.status_code, 200, progress.data)
        complete = self.client.post(
            BASE + f"maintenance-work-orders/{order.data['id']}/transition/",
            {"status": "completed"}, format="json", **self.headers,
        )
        self.assertEqual(complete.status_code, 200, complete.data)
        self.assertIsNotNone(complete.data["completed_at"])

    def test_inventory_ledger_prevents_stock_from_becoming_negative(self):
        item = self.post("inventory-items", {
            "sku": "STATIONERY-001", "name": "Exercise books", "unit": "pack",
            "reorder_level": "10.000",
        })
        self.assertEqual(item.status_code, 201, item.data)
        receipt = self.post("inventory-movements", {
            "item": item.data["id"], "movement_type": "received",
            "quantity": "12.000", "unit_cost": "250.00",
        })
        self.assertEqual(receipt.status_code, 201, receipt.data)
        excessive_issue = self.post("inventory-movements", {
            "item": item.data["id"], "movement_type": "issued",
            "quantity": "13.000",
        })
        self.assertEqual(excessive_issue.status_code, 400)
        issue = self.post("inventory-movements", {
            "item": item.data["id"], "movement_type": "issued",
            "quantity": "5.000",
        })
        self.assertEqual(issue.status_code, 201, issue.data)
        adjustment = self.post("inventory-movements", {
            "item": item.data["id"], "movement_type": "adjustment",
            "adjustment_direction": "decrease", "quantity": "8.000",
        })
        self.assertEqual(adjustment.status_code, 400)

    def test_procurement_approval_order_and_receipt_feed_inventory(self):
        item = self.post("inventory-items", {
            "sku": "LAB-GLASS-01", "name": "Beakers", "unit": "each",
        })
        supplier = self.post("suppliers", {
            "code": "SUP-001", "name": "Example Education Supplies",
        })
        request = self.post("purchase-requests", {
            "reference": "PR-001", "requested_by": str(self.staff.pk),
            "title": "Laboratory beakers", "justification": "Replace damaged stock.",
        })
        self.assertEqual(request.status_code, 201, request.data)
        submitted = self.client.post(
            BASE + f"purchase-requests/{request.data['id']}/submit/",
            {}, format="json", **self.headers,
        )
        self.assertEqual(submitted.status_code, 200)
        same_person_review = self.client.post(
            BASE + f"purchase-requests/{request.data['id']}/review/",
            {"decision": "approved"}, format="json", **self.headers,
        )
        self.assertEqual(same_person_review.status_code, 400)
        self.client.force_authenticate(user=self.approver)
        approved = self.client.post(
            BASE + f"purchase-requests/{request.data['id']}/review/",
            {"decision": "approved"}, format="json", **self.headers,
        )
        self.assertEqual(approved.status_code, 200, approved.data)
        order = self.post("purchase-orders", {
            "reference": "PO-001", "supplier": supplier.data["id"],
            "purchase_request": request.data["id"],
        })
        self.assertEqual(order.status_code, 201, order.data)
        line = self.post("purchase-order-lines", {
            "purchase_order": order.data["id"], "item": item.data["id"],
            "description": "Beakers", "quantity": "10.000", "unit_price": "120.00",
        })
        self.assertEqual(line.status_code, 201, line.data)
        issued = self.client.post(
            BASE + f"purchase-orders/{order.data['id']}/issue/",
            {}, format="json", **self.headers,
        )
        self.assertEqual(issued.status_code, 200, issued.data)
        self.assertEqual(issued.data["subtotal"], "1200.00")
        receipt = self.post("goods-receipts", {
            "reference": "GR-001", "purchase_order": order.data["id"],
        })
        self.assertEqual(receipt.status_code, 201, receipt.data)
        received = self.post("goods-receipt-lines", {
            "receipt": receipt.data["id"], "purchase_order_line": line.data["id"],
            "quantity_received": "6.000",
        })
        self.assertEqual(received.status_code, 201, received.data)
        from .models import PurchaseOrder
        order_record = PurchaseOrder.objects.get(pk=order.data["id"])
        self.assertEqual(order_record.status, "partially_received")
        self.assertEqual(InventoryMovement.objects.filter(item_id=item.data["id"], movement_type="received").count(), 1)

    def test_atomic_purchase_order_receiving_posts_stock_and_rejects_over_receipt(self):
        item = self.post("inventory-items", {"sku": "RECEIVE-01", "name": "Lab gloves"})
        supplier = self.post("suppliers", {"code": "SUP-RECEIVE", "name": "Receiving Supplier"})
        order = self.post("purchase-orders", {
            "reference": "PO-RECEIVE", "supplier": supplier.data["id"],
        })
        line = self.post("purchase-order-lines", {
            "purchase_order": order.data["id"], "item": item.data["id"],
            "description": "Lab gloves", "quantity": "12.000", "unit_price": "25.00",
        })
        self.assertEqual(line.status_code, 201, line.data)
        issued = self.client.post(
            BASE + f"purchase-orders/{order.data['id']}/issue/",
            {}, format="json", **self.headers,
        )
        self.assertEqual(issued.status_code, 200, issued.data)
        received = self.client.post(
            BASE + f"purchase-orders/{order.data['id']}/receive/",
            {
                "reference": "GR-ATOMIC-01",
                "lines": [{
                    "purchase_order_line": line.data["id"],
                    "quantity_received": "12.000",
                }],
            },
            format="json", **self.headers,
        )
        self.assertEqual(received.status_code, 201, received.data)
        self.assertEqual(received.data["purchase_order"]["status"], "received")
        self.assertEqual(
            InventoryMovement.objects.filter(item_id=item.data["id"], movement_type="received").count(),
            1,
        )
        over_receipt = self.client.post(
            BASE + f"purchase-orders/{order.data['id']}/receive/",
            {
                "reference": "GR-ATOMIC-02",
                "lines": [{
                    "purchase_order_line": line.data["id"],
                    "quantity_received": "1.000",
                }],
            },
            format="json", **self.headers,
        )
        self.assertEqual(over_receipt.status_code, 400)
        self.assertEqual(
            InventoryMovement.objects.filter(item_id=item.data["id"], movement_type="received").count(),
            1,
        )
        from .models import GoodsReceipt
        self.assertEqual(GoodsReceipt.objects.filter(purchase_order_id=order.data["id"]).count(), 1)

    def test_purchase_order_and_first_line_are_created_atomically(self):
        supplier = self.post("suppliers", {
            "code": "SUP-ATOMIC-PO", "name": "Atomic Purchase Supplier",
        })
        item = self.post("inventory-items", {
            "sku": "ATOMIC-PO-ITEM", "name": "Lab notebooks",
        })
        response = self.client.post(
            BASE + "purchase-orders/create_with_lines/",
            {
                "reference": "PO-ATOMIC-01",
                "supplier": supplier.data["id"],
                "line": {
                    "item": item.data["id"],
                    "description": "Lab notebooks",
                    "quantity": "20.000",
                    "unit_price": "15.00",
                },
            },
            format="json", **self.headers,
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(str(response.data["line"]["purchase_order"]), response.data["purchase_order"]["id"])
        self.assertEqual(response.data["line"]["quantity"], "20.000")

        invalid = self.client.post(
            BASE + "purchase-orders/create_with_lines/",
            {
                "reference": "PO-ATOMIC-INVALID",
                "supplier": supplier.data["id"],
                "line": {
                    "item": item.data["id"],
                    "description": "Invalid quantity",
                    "quantity": "0",
                    "unit_price": "15.00",
                },
            },
            format="json", **self.headers,
        )
        self.assertEqual(invalid.status_code, 400)
        from .models import PurchaseOrder
        self.assertFalse(PurchaseOrder.objects.filter(reference="PO-ATOMIC-INVALID").exists())

    def test_visitor_check_in_and_check_out_are_explicit_actions(self):
        visitor = self.post("visitor-profiles", {
            "full_name": "Example Visitor", "organisation": "Community Partner",
        })
        self.assertEqual(visitor.status_code, 201, visitor.data)
        visit = self.post("visitor-visits", {
            "visitor": visitor.data["id"], "host": str(self.staff.pk),
            "purpose": "Parent meeting",
        })
        self.assertEqual(visit.status_code, 201, visit.data)
        checked_in = self.client.post(
            BASE + f"visitor-visits/{visit.data['id']}/check_in/",
            {}, format="json", **self.headers,
        )
        self.assertEqual(checked_in.status_code, 200, checked_in.data)
        checked_out = self.client.post(
            BASE + f"visitor-visits/{visit.data['id']}/check_out/",
            {}, format="json", **self.headers,
        )
        self.assertEqual(checked_out.status_code, 200, checked_out.data)
        self.assertEqual(checked_out.data["status"], "checked_out")

    def test_operational_records_are_tenant_scoped_and_role_protected(self):
        self.client.force_authenticate(user=self.teacher)
        denied = self.client.get(BASE + "library-books/", **self.headers)
        self.assertEqual(denied.status_code, 403)
        self.client.force_authenticate(user=self.owner)
        wrong_school = self.client.get(
            BASE + "library-books/",
            HTTP_X_SCHOOL_ID=str(self.other_school.pk),
        )
        self.assertEqual(wrong_school.status_code, 403)

    def test_cross_school_student_cannot_be_linked_to_transport_allocation(self):
        other_student = Student.objects.create(
            school=self.other_school, admission_number="OTHER-001",
            first_name="Other", last_name="Student",
        )
        vehicle = self.post("transport-vehicles", {
            "registration": "BUS-OPS-02", "capacity": 10,
        })
        route = self.post("transport-routes", {
            "name": "Local route", "code": "LOCAL-02", "vehicle": vehicle.data["id"],
        })
        response = self.post("transport-allocations", {
            "route": route.data["id"], "student": str(other_student.pk),
            "starts_on": date.today().isoformat(),
        })
        self.assertEqual(response.status_code, 400)

    def test_facility_buildings_spaces_assets_and_inspection_queue(self):
        building = self.post("facility-buildings", {
            "code": "BLK-OPS", "name": "Operations Block",
        })
        self.assertEqual(building.status_code, 201, building.data)
        space = self.post("facility-spaces", {
            "code": "OPS-ROOM-1", "name": "Operations Room",
            "building_record": building.data["id"], "space_type": "office",
        })
        self.assertEqual(space.status_code, 201, space.data)
        asset = self.post("facility-assets", {
            "asset_tag": "OPS-ASSET-01", "name": "Projector",
            "space": space.data["id"], "condition": "good",
        })
        self.assertEqual(asset.status_code, 201, asset.data)
        inspection = self.post("facility-inspections", {
            "space": space.data["id"], "scheduled_on": date.today().isoformat(),
        })
        self.assertEqual(inspection.status_code, 201, inspection.data)
        due = self.client.get(BASE + "facility-inspections/due_soon/", **self.headers)
        self.assertEqual(due.status_code, 200)
        self.assertEqual(len(due.data), 1)
        completed = self.client.post(
            BASE + f"facility-inspections/{inspection.data['id']}/complete/",
            {"outcome": "passed"}, format="json", **self.headers,
        )
        self.assertEqual(completed.status_code, 200, completed.data)
        self.assertEqual(completed.data["outcome"], "passed")
        self.assertTrue(completed.data["completed_on"])
        due_after = self.client.get(BASE + "facility-inspections/due_soon/", **self.headers)
        self.assertEqual(due_after.data, [])

    def test_transport_route_and_ordered_stops_are_created_atomically(self):
        vehicle = self.post("transport-vehicles", {
            "registration": "BUS-STOP-01", "capacity": 30,
        })
        driver = self.post("transport-drivers", {
            "staff": str(self.staff.pk), "licence_reference": "LIC-STOP-01",
            "licence_expires_on": (date.today() + timedelta(days=365)).isoformat(),
        })
        self.assertEqual(driver.status_code, 201, driver.data)
        base_payload = {
            "vehicle": vehicle.data["id"], "driver": str(self.staff.pk),
            "name": "Ordered Stops Route",
        }
        invalid = self.client.post(
            BASE + "transport-routes/create_with_stops/",
            {
                "route": {**base_payload, "code": "ROUTE-ROLLBACK"},
                "stops": [{}],
            },
            format="json", **self.headers,
        )
        self.assertEqual(invalid.status_code, 400)
        from .models import TransportRoute
        self.assertFalse(TransportRoute.objects.filter(code="ROUTE-ROLLBACK").exists())

        created = self.client.post(
            BASE + "transport-routes/create_with_stops/",
            {
                "route": {**base_payload, "code": "ROUTE-ORDERED"},
                "stops": [{"name": "North Gate"}, {"name": "Library Corner"}],
            },
            format="json", **self.headers,
        )
        self.assertEqual(created.status_code, 201, created.data)
        self.assertEqual([item["sequence"] for item in created.data["stops"]], [1, 2])
        self.assertEqual([item["name"] for item in created.data["stops"]], ["North Gate", "Library Corner"])

    def test_transport_driver_and_inspection_due_queue(self):
        driver = self.post("transport-drivers", {
            "staff": str(self.staff.pk), "licence_reference": "LIC-OPS-001",
        })
        self.assertEqual(driver.status_code, 201, driver.data)
        vehicle = self.post("transport-vehicles", {
            "registration": "BUS-OPS-03", "capacity": 20,
        })
        self.assertEqual(vehicle.status_code, 201, vehicle.data)
        inspection = self.post("transport-inspections", {
            "vehicle": vehicle.data["id"], "inspected_on": date.today().isoformat(),
            "next_due_on": (date.today() + timedelta(days=10)).isoformat(),
            "outcome": "pass",
        })
        self.assertEqual(inspection.status_code, 201, inspection.data)
        due = self.client.get(BASE + "transport-inspections/due_soon/", **self.headers)
        self.assertEqual(due.status_code, 200)
        self.assertEqual(len(due.data), 1)

    def test_staff_attendance_clock_out_action(self):
        attendance = self.post("staff-attendance", {
            "staff": str(self.staff.pk), "attendance_date": date.today().isoformat(),
            "attendance_status": "present", "check_in": "08:00:00",
        })
        self.assertEqual(attendance.status_code, 201, attendance.data)
        result = self.client.post(
            BASE + f"staff-attendance/{attendance.data['id']}/clock_out/",
            {}, format="json", **self.headers,
        )
        self.assertEqual(result.status_code, 200, result.data)
        self.assertTrue(result.data["check_out"])

    def test_visitor_personal_data_is_anonymised_only_after_retention(self):
        visitor = self.post("visitor-profiles", {
            "full_name": "Retention Visitor", "phone": "+920000000",
            "email": "visitor@example.test", "organisation": "Example Group",
        })
        self.assertEqual(visitor.status_code, 201, visitor.data)
        visit = self.post("visitor-visits", {
            "visitor": visitor.data["id"], "purpose": "Retention test",
            "retention_until": (date.today() + timedelta(days=30)).isoformat(),
        })
        self.assertEqual(visit.status_code, 201, visit.data)
        premature = self.client.post(
            BASE + f"visitor-profiles/{visitor.data['id']}/anonymise/",
            {}, format="json", **self.headers,
        )
        self.assertEqual(premature.status_code, 400)
        from .models import VisitorVisit
        VisitorVisit.objects.filter(pk=visit.data["id"]).update(
            retention_until=date.today() - timedelta(days=1)
        )
        checked_in = self.client.post(
            BASE + f"visitor-visits/{visit.data['id']}/check_in/",
            {}, format="json", **self.headers,
        )
        self.assertEqual(checked_in.status_code, 200)
        active_visit = self.client.post(
            BASE + f"visitor-profiles/{visitor.data['id']}/anonymise/",
            {}, format="json", **self.headers,
        )
        self.assertEqual(active_visit.status_code, 400)
        self.client.post(
            BASE + f"visitor-visits/{visit.data['id']}/check_out/",
            {}, format="json", **self.headers,
        )
        anonymised = self.client.post(
            BASE + f"visitor-profiles/{visitor.data['id']}/anonymise/",
            {}, format="json", **self.headers,
        )
        self.assertEqual(anonymised.status_code, 200, anonymised.data)
        self.assertEqual(anonymised.data["full_name"], "Anonymised visitor")
        self.assertEqual(anonymised.data["phone"], "")
        self.assertTrue(anonymised.data["anonymised_at"])

    def test_stock_ledger_rows_cannot_be_edited_or_deleted(self):
        item = self.post("inventory-items", {"sku": "LEDGER-001", "name": "Paper"})
        movement = self.post("inventory-movements", {
            "item": item.data["id"], "movement_type": "received", "quantity": "10.000",
        })
        self.assertEqual(movement.status_code, 201, movement.data)
        edited = self.client.patch(
            BASE + f"inventory-movements/{movement.data['id']}/",
            {"quantity": "1.000"}, format="json", **self.headers,
        )
        self.assertEqual(edited.status_code, 405)
        deleted = self.client.delete(
            BASE + f"inventory-movements/{movement.data['id']}/", **self.headers,
        )
        self.assertEqual(deleted.status_code, 405)

    def test_campus_membership_cannot_link_staff_from_another_campus(self):
        other_campus = Campus.objects.create(
            school=self.school, name="West Campus", code="WEST",
        )
        other_staff = StaffProfile.objects.create(
            school=self.school, employee_number="EMP-WEST",
            full_name="West Campus Staff", job_title="Teacher",
            campus=other_campus,
        )
        response = self.post("leave-requests", {
            "staff": str(other_staff.pk), "leave_type": "annual",
            "starts_on": date.today().isoformat(),
            "ends_on": (date.today() + timedelta(days=1)).isoformat(),
        })
        self.assertEqual(response.status_code, 400)

    def test_operational_record_history_is_audited_and_tenant_scoped(self):
        route = self.post("transport-routes", {
            "reference": "ROUTE-HISTORY", "code": "HISTORY-01", "name": "History Route",
        })
        self.assertEqual(route.status_code, 201, route.data)
        updated = self.client.patch(
            BASE + f"transport-routes/{route.data['id']}/",
            {"name": "Updated History Route"}, format="json", **self.headers,
        )
        self.assertEqual(updated.status_code, 200, updated.data)
        history = self.client.get(
            BASE + f"transport-routes/{route.data['id']}/history/",
            **self.headers,
        )
        self.assertEqual(history.status_code, 200, history.data)
        self.assertEqual(len(history.data), 2)
        self.assertTrue(any("updated" in event["action"] for event in history.data))
        self.assertTrue(all(event["object_id"] if "object_id" in event else True for event in history.data))

        denied = self.client.get(
            BASE + f"transport-routes/{route.data['id']}/history/",
            HTTP_X_SCHOOL_ID=str(self.other_school.pk),
        )
        self.assertEqual(denied.status_code, 403)

    def test_every_state_change_creates_a_school_audit_event(self):
        visitor = self.post("visitor-profiles", {"full_name": "Audit Visitor"})
        visit = self.post("visitor-visits", {
            "visitor": visitor.data["id"], "purpose": "Audit test",
        })
        self.client.post(
            BASE + f"visitor-visits/{visit.data['id']}/check_in/",
            {}, format="json", **self.headers,
        )
        self.assertTrue(AuditEvent.objects.filter(
            school=self.school, actor=self.owner,
            action="institute_ops_visitor_checked_in",
            object_id=visit.data["id"],
        ).exists())
