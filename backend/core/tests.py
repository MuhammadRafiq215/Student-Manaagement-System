from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.utils import timezone
from django.test import TestCase, override_settings
from django.core import mail
from rest_framework.test import APITestCase
from rest_framework.authtoken.models import Token

from .models import ClassSubject, GradeEntry, School, SchoolMembership, Student

User = get_user_model()


class ServiceHealthTests(APITestCase):
    def test_liveness_endpoint_is_public(self):
        response = self.client.get("/health/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["status"], "ok")
        self.assertEqual(response.data["service"], "northstar-api")

    def test_readiness_endpoint_confirms_database_connection(self):
        response = self.client.get("/ready/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["status"], "ok")
        self.assertEqual(response.data["database"], "ok")
        self.assertEqual(response.data["cache"], "ok")
        self.assertIn(response.data["email_delivery"], {"configured", "not_configured"})


class AuthenticationLifecycleTests(APITestCase):
    def test_sign_out_revokes_the_current_api_token(self):
        user = User.objects.create_user(
            username="logout-owner", password="test-password-123"
        )
        token = Token.objects.create(user=user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")

        response = self.client.post("/api/logout/")

        self.assertEqual(response.status_code, 200)
        self.assertFalse(Token.objects.filter(pk=token.pk).exists())
        protected_response = self.client.get("/api/schools/")
        self.assertEqual(protected_response.status_code, 401)


class TenantBoundaryTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(username="staff-one", password="test-password-123")
        self.other_user = User.objects.create_user(username="staff-two", password="test-password-123")
        self.school = School.objects.create(name="Northstar Demo", slug="northstar-demo")
        self.other_school = School.objects.create(name="Other Demo", slug="other-demo")
        SchoolMembership.objects.create(user=self.user, school=self.school, role="admin")
        SchoolMembership.objects.create(user=self.other_user, school=self.other_school, role="admin")
        Student.objects.create(
            school=self.school, admission_number="N-001",
            first_name="Amina", last_name="Example",
        )
        self.client.force_authenticate(user=self.user)


    def test_school_admin_can_create_and_list_operational_records(self):
        payload = {
            "module": "library",
            "record_type": "book",
            "reference": "LIB-0001",
            "title": "Introduction to Biology",
            "status": "active",
            "payload": {"author": "A. Example", "copies": "4"},
        }
        created = self.client.post(
            "/api/operations/", payload, format="json",
            HTTP_X_SCHOOL_ID=str(self.school.id),
        )
        self.assertEqual(created.status_code, 201, created.data)
        listed = self.client.get(
            "/api/operations/?module=library&record_type=book",
            HTTP_X_SCHOOL_ID=str(self.school.id),
        )
        self.assertEqual(listed.status_code, 200)
        self.assertEqual(listed.data["count"], 1)
        self.assertEqual(listed.data["results"][0]["reference"], "LIB-0001")

    def test_operational_records_are_isolated_by_school(self):
        self.client.post(
            "/api/operations/",
            {"module": "transport", "record_type": "vehicle", "reference": "BUS-1",
             "title": "School bus", "status": "active", "payload": {"capacity": "30"}},
            format="json", HTTP_X_SCHOOL_ID=str(self.school.id),
        )
        response = self.client.get(
            "/api/operations/?module=transport",
            HTTP_X_SCHOOL_ID=str(self.other_school.id),
        )
        self.assertEqual(response.status_code, 403)

    def test_teacher_cannot_read_or_create_admin_operations_records(self):
        SchoolMembership.objects.filter(user=self.user, school=self.school).update(role="teacher")
        denied_read = self.client.get(
            "/api/operations/?module=library",
            HTTP_X_SCHOOL_ID=str(self.school.id),
        )
        denied_write = self.client.post(
            "/api/operations/",
            {"module": "library", "record_type": "book", "reference": "LIB-2",
             "title": "Restricted", "payload": {}},
            format="json", HTTP_X_SCHOOL_ID=str(self.school.id),
        )
        self.assertEqual(denied_read.status_code, 403)
        self.assertEqual(denied_write.status_code, 403)

    def test_operational_record_type_must_match_workspace(self):
        response = self.client.post(
            "/api/operations/",
            {"module": "library", "record_type": "vehicle", "reference": "BAD-1",
             "title": "Invalid cross-module record", "payload": {}},
            format="json", HTTP_X_SCHOOL_ID=str(self.school.id),
        )
        self.assertEqual(response.status_code, 400)

    def test_library_loan_requires_available_catalogue_copy(self):
        from .models import OperationalRecord
        OperationalRecord.objects.create(
            school=self.school, module="library", record_type="book",
            reference="BIO-1", title="Biology", status="active",
            payload={"source_fields": {"copies": "1"}},
        )
        first = self.client.post(
            "/api/operations/",
            {"module": "library", "record_type": "loan", "reference": "LOAN-1",
             "title": "Biology loan", "status": "on_loan",
             "payload": {"source_fields": {"book_reference": "BIO-1", "issued_on": "2026-12-01", "due_on": "2026-12-10"}}},
            format="json", HTTP_X_SCHOOL_ID=str(self.school.id),
        )
        self.assertEqual(first.status_code, 201, first.data)
        second = self.client.post(
            "/api/operations/",
            {"module": "library", "record_type": "loan", "reference": "LOAN-2",
             "title": "Second Biology loan", "status": "on_loan",
             "payload": {"source_fields": {"book_reference": "BIO-1", "issued_on": "2026-12-02", "due_on": "2026-12-11"}}},
            format="json", HTTP_X_SCHOOL_ID=str(self.school.id),
        )
        self.assertEqual(second.status_code, 400)

    def test_inventory_cannot_issue_more_than_available_stock(self):
        from .models import OperationalRecord
        OperationalRecord.objects.create(
            school=self.school, module="inventory", record_type="movement",
            reference="MOV-IN-1", title="Stock received", status="active",
            payload={"source_fields": {"item_code": "PAPER-1", "movement_type": "received", "quantity": "5"}},
        )
        response = self.client.post(
            "/api/operations/",
            {"module": "inventory", "record_type": "movement", "reference": "MOV-OUT-1",
             "title": "Stock issued", "status": "active",
             "payload": {"source_fields": {"item_code": "PAPER-1", "movement_type": "issued", "quantity": "6"}}},
            format="json", HTTP_X_SCHOOL_ID=str(self.school.id),
        )
        self.assertEqual(response.status_code, 400)

    def test_transport_route_capacity_is_enforced(self):
        from .models import OperationalRecord
        OperationalRecord.objects.create(
            school=self.school, module="transport", record_type="route",
            reference="R-1", title="North route", status="active",
            payload={"source_fields": {"capacity": "1"}},
        )
        first = self.client.post(
            "/api/operations/",
            {"module": "transport", "record_type": "allocation", "reference": "AL-1",
             "title": "Student allocation one", "status": "active",
             "payload": {"source_fields": {"route_code": "R-1", "student_id": "N-001"}}},
            format="json", HTTP_X_SCHOOL_ID=str(self.school.id),
        )
        self.assertEqual(first.status_code, 201, first.data)
        second = self.client.post(
            "/api/operations/",
            {"module": "transport", "record_type": "allocation", "reference": "AL-2",
             "title": "Student allocation two", "status": "active",
             "payload": {"source_fields": {"route_code": "R-1", "student_id": "N-002"}}},
            format="json", HTTP_X_SCHOOL_ID=str(self.school.id),
        )
        self.assertEqual(second.status_code, 400)

    def test_events_have_a_dedicated_module(self):
        response = self.client.post(
            "/api/operations/",
            {"module": "events", "record_type": "event", "reference": "EVT-1",
             "title": "Science fair", "status": "scheduled",
             "payload": {"event_date": "2026-12-12", "kind": "school_event"}},
            format="json", HTTP_X_SCHOOL_ID=str(self.school.id),
        )
        self.assertEqual(response.status_code, 201, response.data)

    def test_member_can_list_own_school_students(self):
        response = self.client.get("/api/students/", HTTP_X_SCHOOL_ID=str(self.school.id))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["admission_number"], "N-001")

    def test_cross_school_access_is_denied(self):
        response = self.client.get("/api/students/", HTTP_X_SCHOOL_ID=str(self.other_school.id))
        self.assertEqual(response.status_code, 403)

    def test_school_header_is_required(self):
        response = self.client.get("/api/students/")
        self.assertEqual(response.status_code, 403)

    def test_admin_cannot_permanently_delete_student(self):
        student = Student.objects.get(school=self.school, admission_number="N-001")
        response = self.client.delete(
            f"/api/students/{student.id}/",
            HTTP_X_SCHOOL_ID=str(self.school.id),
        )
        self.assertEqual(response.status_code, 405)
        self.assertTrue(Student.objects.filter(pk=student.pk).exists())

    def test_non_admin_cannot_create_students(self):
        SchoolMembership.objects.filter(user=self.user, school=self.school).update(role="teacher")
        response = self.client.post(
            "/api/students/",
            {"admission_number": "N-002", "first_name": "Sam", "last_name": "Example"},
            format="json",
            HTTP_X_SCHOOL_ID=str(self.school.id),
        )
        self.assertEqual(response.status_code, 403)

    def test_guardian_cannot_read_school_wide_student_directory(self):
        SchoolMembership.objects.filter(user=self.user, school=self.school).update(role="guardian")
        response = self.client.get("/api/students/", HTTP_X_SCHOOL_ID=str(self.school.id))
        self.assertEqual(response.status_code, 403)

    def test_student_cannot_read_school_wide_student_directory(self):
        SchoolMembership.objects.filter(user=self.user, school=self.school).update(role="student")
        response = self.client.get("/api/students/", HTTP_X_SCHOOL_ID=str(self.school.id))
        self.assertEqual(response.status_code, 403)

    @override_settings(
        EMAIL_HOST="localhost",
        EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
        DEFAULT_FROM_EMAIL="Northstar <accounts@example.test>",
    )
    def test_school_signup_creates_pending_owner_and_school(self):
        cache.clear()
        mail.outbox = []
        response = self.client.post(
            "/api/signup/",
            {
                "username": "new-owner",
                "email": "owner@example.com",
                "password": "A-Strong-Test-Password-739!",
                "school_name": "Example Academy",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 202)
        self.assertNotIn("token", response.data)
        self.assertEqual(len(mail.outbox), 1)
        owner = User.objects.get(username="new-owner")
        self.assertFalse(owner.is_active)
        membership = SchoolMembership.objects.get(user=owner)
        self.assertEqual(membership.role, SchoolMembership.Role.OWNER)
        self.assertEqual(membership.school.name, "Example Academy")

    def test_school_signup_rejects_duplicate_username(self):
        cache.clear()
        response = self.client.post(
            "/api/signup/",
            {
                "username": "staff-one",
                "email": "another@example.com",
                "password": "A-Strong-Test-Password-739!",
                "school_name": "Another Academy",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(School.objects.filter(name="Another Academy").count(), 0)

    def test_token_endpoint_rate_limits_login_attempts(self):
        cache.clear()
        responses = [
            self.client.post(
                "/api/token/",
                {"username": "unknown-user", "password": "incorrect-password"},
                format="json",
            )
            for _ in range(6)
        ]
        self.assertEqual([response.status_code for response in responses[:5]], [400] * 5)
        self.assertEqual(responses[5].status_code, 429)


class SchoolOperationsAPITests(TenantBoundaryTests):
    def test_admission_applications_are_school_scoped(self):
        payload = {
            "application_number": "APP-001",
            "applicant_first_name": "Sara",
            "applicant_last_name": "Example",
            "applying_for_grade": "Grade 7",
            "guardian_name": "Parent Example",
            "guardian_email": "parent@example.com",
            "status": "submitted",
        }
        response = self.client.post(
            "/api/admissions/", payload, format="json",
            HTTP_X_SCHOOL_ID=str(self.school.id),
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["application_number"], "APP-001")
        other_response = self.client.get(
            "/api/admissions/", HTTP_X_SCHOOL_ID=str(self.other_school.id)
        )
        self.assertEqual(other_response.status_code, 403)

    def test_school_owned_records_require_school_membership(self):
        response = self.client.get("/api/guardians/")
        self.assertEqual(response.status_code, 403)

    def test_cross_school_linked_records_are_rejected(self):
        other_student = Student.objects.create(
            school=self.other_school, admission_number="O-001",
            first_name="Other", last_name="Learner",
        )
        guardian = __import__("core.models", fromlist=["Guardian"]).Guardian.objects.create(
            school=self.school, full_name="Parent Example", email="parent@example.com"
        )
        response = self.client.post(
            "/api/student-guardians/",
            {"student": str(other_student.id), "guardian": str(guardian.id)},
            format="json", HTTP_X_SCHOOL_ID=str(self.school.id),
        )
        self.assertEqual(response.status_code, 400)

    def test_fee_invoice_rejects_student_from_another_school(self):
        from .models import FeeInvoice

        foreign_student = Student.objects.create(
            school=self.other_school, admission_number="O-INV-001",
            first_name="Mina", last_name="Example",
        )
        response = self.client.post(
            "/api/fee-invoices/",
            {
                "student": str(foreign_student.id),
                "invoice_number": "INV-CROSS-001",
                "description": "Fictional term fee",
                "amount_due": "100.00",
                "due_date": "2026-12-30",
                "status": "issued",
            },
            format="json",
            HTTP_X_SCHOOL_ID=str(self.school.id),
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(FeeInvoice.objects.filter(
            school=self.school, invoice_number="INV-CROSS-001"
        ).exists())

    def test_fee_payment_rejects_invoice_from_another_school(self):
        from .models import FeeInvoice, FeePayment

        foreign_student = Student.objects.create(
            school=self.other_school, admission_number="O-PAY-001",
            first_name="Noor", last_name="Example",
        )
        foreign_invoice = FeeInvoice.objects.create(
            school=self.other_school,
            student=foreign_student,
            invoice_number="INV-FOREIGN-001",
            description="Fictional fee",
            amount_due="100.00",
            due_date="2026-12-30",
            status="issued",
        )
        response = self.client.post(
            "/api/fee-payments/",
            {
                "invoice": str(foreign_invoice.id),
                "amount": "25.00",
                "paid_on": "2026-12-30",
                "method": "cash",
            },
            format="json",
            HTTP_X_SCHOOL_ID=str(self.school.id),
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(FeePayment.objects.filter(
            school=self.school, invoice=foreign_invoice
        ).exists())

    def test_class_enrollment_rejects_class_from_another_school(self):
        from .models import AcademicYear, SchoolClass

        academic_year = AcademicYear.objects.create(
            school=self.other_school,
            name="2026–2027",
            starts_on="2026-08-01",
            ends_on="2027-06-30",
        )
        foreign_class = SchoolClass.objects.create(
            school=self.other_school,
            name="Grade 7 Blue",
            grade_level="7",
            section="Blue",
            academic_year=academic_year,
        )
        local_student = Student.objects.get(
            school=self.school, admission_number="N-001"
        )
        response = self.client.post(
            "/api/enrollments/",
            {
                "student": str(local_student.id),
                "school_class": str(foreign_class.id),
                "enrolled_on": "2026-12-30",
                "is_active": True,
            },
            format="json",
            HTTP_X_SCHOOL_ID=str(self.school.id),
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(local_student.class_enrollments.filter(
            school=self.school, school_class=foreign_class
        ).exists())

    def test_teacher_cannot_read_school_finance_records(self):
        SchoolMembership.objects.filter(user=self.user, school=self.school).update(role="teacher")
        invoices = self.client.get("/api/fee-invoices/", HTTP_X_SCHOOL_ID=str(self.school.id))
        payments = self.client.get("/api/fee-payments/", HTTP_X_SCHOOL_ID=str(self.school.id))
        self.assertEqual(invoices.status_code, 403)
        self.assertEqual(payments.status_code, 403)

    def test_fee_payment_cannot_exceed_invoice_balance(self):
        from .models import FeeInvoice, FeePayment
        student = Student.objects.get(school=self.school, admission_number="N-001")
        invoice = FeeInvoice.objects.create(
            school=self.school, student=student, invoice_number="INV-100",
            description="Term fee", amount_due="100.00", due_date="2026-12-20",
            status="issued",
        )
        first = self.client.post(
            "/api/fee-payments/",
            {"invoice": str(invoice.id), "amount": "70.00", "paid_on": "2026-12-06", "method": "cash"},
            format="json", HTTP_X_SCHOOL_ID=str(self.school.id),
        )
        self.assertEqual(first.status_code, 201)
        second = self.client.post(
            "/api/fee-payments/",
            {"invoice": str(invoice.id), "amount": "40.00", "paid_on": "2026-12-06", "method": "bank"},
            format="json", HTTP_X_SCHOOL_ID=str(self.school.id),
        )
        self.assertEqual(second.status_code, 400)
        self.assertEqual(FeePayment.objects.filter(invoice=invoice).count(), 1)

    def test_fee_payment_rejects_zero_or_negative_amount(self):
        from .models import FeeInvoice
        student = Student.objects.get(school=self.school, admission_number="N-001")
        invoice = FeeInvoice.objects.create(
            school=self.school, student=student, invoice_number="INV-101",
            description="Term fee", amount_due="100.00", due_date="2026-12-20",
            status="issued",
        )
        response = self.client.post(
            "/api/fee-payments/",
            {"invoice": str(invoice.id), "amount": "0.00", "paid_on": "2026-12-06", "method": "cash"},
            format="json", HTTP_X_SCHOOL_ID=str(self.school.id),
        )
        self.assertEqual(response.status_code, 400)

    def test_teacher_can_write_attendance_but_not_finance(self):
        from .models import AttendanceRecord, SchoolClass, AcademicYear
        membership = SchoolMembership.objects.get(user=self.user, school=self.school)
        membership.role = "teacher"
        membership.save()
        year = AcademicYear.objects.create(
            school=self.school, name="2026", starts_on="2026-01-01", ends_on="2026-12-31"
        )
        school_class = SchoolClass.objects.create(
            school=self.school, name="Grade 10 A", grade_level="10",
            section="A", academic_year=year,
        )
        student = Student.objects.get(school=self.school, admission_number="N-001")
        attendance = self.client.post(
            "/api/attendance/",
            {"student": str(student.id), "school_class": str(school_class.id),
             "attendance_date": "2026-12-01", "status": "present"},
            format="json", HTTP_X_SCHOOL_ID=str(self.school.id),
        )
        self.assertEqual(attendance.status_code, 201)
        invoices = self.client.post(
            "/api/fee-invoices/",
            {"student": str(student.id), "invoice_number": "INV-1",
             "description": "Term fee", "amount_due": "1000.00",
             "due_date": "2026-12-15"},
            format="json", HTTP_X_SCHOOL_ID=str(self.school.id),
        )
        self.assertEqual(invoices.status_code, 403)


class BulkAttendanceAPITests(APITestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user(
            username="attendance-teacher", password="test-password-123"
        )
        self.school = School.objects.create(
            name="Attendance Academy", slug="attendance-academy"
        )
        SchoolMembership.objects.create(
            user=self.user, school=self.school, role=SchoolMembership.Role.TEACHER
        )
        from .models import AcademicYear, SchoolClass
        self.year = AcademicYear.objects.create(
            school=self.school, name="2026", starts_on="2026-01-01",
            ends_on="2026-12-31",
        )
        self.school_class = SchoolClass.objects.create(
            school=self.school, name="Grade 10 A", grade_level="10",
            section="A", academic_year=self.year,
        )
        from .models import Subject, ClassSubject
        subject = Subject.objects.create(school=self.school, name="Mathematics")
        ClassSubject.objects.create(
            school=self.school, school_class=self.school_class,
            subject=subject, teacher=self.user,
        )
        self.student = Student.objects.create(
            school=self.school, admission_number="A-001",
            first_name="Amina", last_name="Example",
            grade="Grade 10", section="A",
        )
        self.client.force_authenticate(user=self.user)

    def submit_register(self, records, school_class=None, attendance_date="2026-12-01"):
        return self.client.post(
            "/api/attendance/bulk/",
            {
                "school_class": str((school_class or self.school_class).pk),
                "attendance_date": attendance_date,
                "records": records,
            },
            format="json",
            HTTP_X_SCHOOL_ID=str(self.school.pk),
        )

    def test_teacher_saves_complete_register_and_audit_event(self):
        response = self.submit_register([
            {"student": str(self.student.pk), "status": "present"}
        ])
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["saved_count"], 1)

        from .models import AttendanceRecord, AuditEvent
        record = AttendanceRecord.objects.get(student=self.student)
        self.assertEqual(record.status, "present")
        self.assertEqual(record.marked_by, self.user)
        event = AuditEvent.objects.get(action="attendance_register_saved")
        self.assertEqual(event.actor, self.user)
        self.assertEqual(event.details["record_count"], 1)

    def test_teacher_cannot_mark_attendance_for_an_unassigned_class(self):
        from .models import ClassSubject, AttendanceRecord
        ClassSubject.objects.filter(
            school=self.school, school_class=self.school_class, teacher=self.user
        ).delete()
        response = self.submit_register([
            {"student": str(self.student.pk), "status": "present"}
        ])
        self.assertEqual(response.status_code, 403)
        self.assertEqual(AttendanceRecord.objects.count(), 0)

    def test_teacher_cannot_mark_attendance_outside_assigned_campus(self):
        from .models import Campus, ClassSubject, AttendanceRecord
        assigned_campus = Campus.objects.create(
            school=self.school, name="Central Campus", code="CENTRAL"
        )
        other_campus = Campus.objects.create(
            school=self.school, name="North Campus", code="NORTH"
        )
        SchoolMembership.objects.filter(
            user=self.user, school=self.school
        ).update(campus=assigned_campus)
        self.school_class.campus = other_campus
        self.school_class.save(update_fields=["campus"])
        self.assertTrue(ClassSubject.objects.filter(
            school=self.school, school_class=self.school_class, teacher=self.user
        ).exists())
        response = self.submit_register([
            {"student": str(self.student.pk), "status": "present"}
        ])
        self.assertEqual(response.status_code, 403)
        self.assertEqual(AttendanceRecord.objects.count(), 0)

    def test_invalid_student_rejects_entire_register_without_partial_writes(self):
        other_school = School.objects.create(
            name="Separate Academy", slug="separate-academy"
        )
        other_student = Student.objects.create(
            school=other_school, admission_number="X-001",
            first_name="Other", last_name="Learner",
        )
        response = self.submit_register([
            {"student": str(self.student.pk), "status": "present"},
            {"student": str(other_student.pk), "status": "absent"},
        ])
        self.assertEqual(response.status_code, 400)
        from .models import AttendanceRecord
        self.assertEqual(AttendanceRecord.objects.count(), 0)

    def test_duplicate_student_rows_are_rejected(self):
        student_id = str(self.student.pk)
        response = self.submit_register([
            {"student": student_id, "status": "present"},
            {"student": student_id, "status": "late"},
        ])
        self.assertEqual(response.status_code, 400)

    def test_student_outside_selected_class_roster_is_rejected(self):
        from .models import AttendanceRecord
        other_student = Student.objects.create(
            school=self.school, admission_number="A-002",
            first_name="Zara", last_name="Example",
            grade="Grade 9", section="B",
        )
        response = self.submit_register([
            {"student": str(other_student.pk), "status": "present"}
        ])
        self.assertEqual(response.status_code, 400)
        self.assertEqual(AttendanceRecord.objects.count(), 0)

    def test_malformed_identifiers_return_validation_errors(self):
        response = self.submit_register([{"student": "not-a-uuid", "status": "present"}])
        self.assertEqual(response.status_code, 400)

    def test_register_cannot_move_existing_daily_attendance_to_another_class(self):
        from .models import AttendanceRecord, SchoolClass
        other_class = SchoolClass.objects.create(
            school=self.school, name="Grade 10 B", grade_level="10",
            section="B", academic_year=self.year,
        )
        AttendanceRecord.objects.create(
            school=self.school, student=self.student, school_class=other_class,
            attendance_date="2026-12-01", status="present",
        )
        response = self.submit_register(
            [{"student": str(self.student.pk), "status": "absent"}]
        )
        self.assertEqual(response.status_code, 409)
        self.assertEqual(
            AttendanceRecord.objects.get(student=self.student).school_class,
            other_class,
        )



class HealthEndpointTests(APITestCase):
    def test_health_endpoint_is_public_and_reports_service(self):
        response = self.client.get("/health/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, {"status": "ok", "service": "northstar-api"})


class SchoolAnnouncementAPITests(APITestCase):
    def setUp(self):
        cache.clear()
        self.admin = User.objects.create_user(username="notice-admin", password="test-password-123")
        self.teacher = User.objects.create_user(username="notice-teacher", password="test-password-123")
        self.student = User.objects.create_user(username="notice-student", password="test-password-123")
        self.guardian = User.objects.create_user(username="notice-guardian", password="test-password-123")
        self.school = School.objects.create(name="Notice Academy", slug="notice-academy")
        SchoolMembership.objects.create(user=self.admin, school=self.school, role="admin")
        SchoolMembership.objects.create(user=self.teacher, school=self.school, role="teacher")
        SchoolMembership.objects.create(user=self.student, school=self.school, role="student")
        SchoolMembership.objects.create(user=self.guardian, school=self.school, role="guardian")
        self.headers = {"HTTP_X_SCHOOL_ID": str(self.school.pk)}

    def test_admin_can_create_and_publish_announcement_with_audit_events(self):
        from .models import AuditEvent, SchoolAnnouncement
        self.client.force_authenticate(user=self.admin)
        created = self.client.post(
            "/api/announcements/",
            {"title": "Term dates", "message": "The term begins on Monday.",
             "audience": "all_school", "category": "Academics"},
            format="json", **self.headers,
        )
        self.assertEqual(created.status_code, 201)
        self.assertEqual(created.data["status"], "draft")
        published = self.client.patch(
            f"/api/announcements/{created.data['id']}/",
            {"status": "published"}, format="json", **self.headers,
        )
        self.assertEqual(published.status_code, 200)
        self.assertIsNotNone(published.data["published_at"])
        self.assertEqual(
            AuditEvent.objects.filter(
                school=self.school, object_type="SchoolAnnouncement"
            ).count(), 2,
        )
        self.assertEqual(
            SchoolAnnouncement.objects.get(pk=created.data["id"]).published_by,
            self.admin,
        )

    def test_teacher_can_create_draft_but_cannot_publish(self):
        self.client.force_authenticate(user=self.teacher)
        created = self.client.post(
            "/api/announcements/",
            {"title": "Class reminder", "message": "Bring your notebook.",
             "audience": "teachers"},
            format="json", **self.headers,
        )
        self.assertEqual(created.status_code, 201)
        self.assertEqual(created.data["status"], "draft")
        attempted = self.client.patch(
            f"/api/announcements/{created.data['id']}/",
            {"status": "published"}, format="json", **self.headers,
        )
        self.assertEqual(attempted.status_code, 400)

    def test_students_and_guardians_only_receive_published_matching_notices(self):
        self.client.force_authenticate(user=self.admin)
        for title, audience, state in [
            ("Everyone", "all_school", "published"),
            ("Parents only", "parents_guardians", "published"),
            ("Students only", "students", "published"),
            ("Draft", "all_school", "draft"),
        ]:
            self.client.post(
                "/api/announcements/",
                {"title": title, "message": "A school update.",
                 "audience": audience, "status": state},
                format="json", **self.headers,
            )
        self.client.force_authenticate(user=self.student)
        student_rows = self.client.get("/api/announcements/", **self.headers).data["results"]
        self.assertEqual({row["title"] for row in student_rows}, {"Everyone", "Students only"})
        self.client.force_authenticate(user=self.guardian)
        guardian_rows = self.client.get("/api/announcements/", **self.headers).data["results"]
        self.assertEqual({row["title"] for row in guardian_rows}, {"Everyone", "Parents only"})

    def test_other_school_membership_cannot_read_this_school_announcements(self):
        other_school = School.objects.create(name="Other Notice School", slug="other-notice-school")
        SchoolMembership.objects.create(user=self.student, school=other_school, role="student")
        self.client.force_authenticate(user=self.student)
        response = self.client.get(
            "/api/announcements/",
            HTTP_X_SCHOOL_ID=str(other_school.pk),
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 0)


class SecureFamilyPortalTests(APITestCase):
    def setUp(self):
        cache.clear()
        from .models import (
            AcademicYear, AttendanceRecord, Guardian, SchoolAnnouncement,
            SchoolClass, StudentGuardian,
        )
        self.AcademicYear = AcademicYear
        self.AttendanceRecord = AttendanceRecord
        self.Guardian = Guardian
        self.SchoolAnnouncement = SchoolAnnouncement
        self.SchoolClass = SchoolClass
        self.StudentGuardian = StudentGuardian

        self.admin = User.objects.create_user(
            username="family-admin", email="admin@family.test",
            password="test-password-123",
        )
        self.guardian_user = User.objects.create_user(
            username="family-parent", email="parent@family.test",
            password="test-password-123",
        )
        self.other_user = User.objects.create_user(
            username="unlinked-parent", email="other@family.test",
            password="test-password-123",
        )
        self.school = School.objects.create(name="Family Academy", slug="family-academy")
        SchoolMembership.objects.create(
            user=self.admin, school=self.school, role=SchoolMembership.Role.ADMIN
        )
        self.year = AcademicYear.objects.create(
            school=self.school, name="2026-2027",
            starts_on="2026-08-01", ends_on="2027-06-30", is_current=True,
        )
        self.school_class = SchoolClass.objects.create(
            school=self.school, name="Grade 8 A", grade_level="8",
            section="A", academic_year=self.year,
        )
        self.student = Student.objects.create(
            school=self.school, admission_number="F-001",
            first_name="Amina", last_name="Example",
            grade="Grade 8", section="A",
        )
        self.unlinked_student = Student.objects.create(
            school=self.school, admission_number="F-002",
            first_name="Bilal", last_name="Example",
            grade="Grade 8", section="A",
        )
        self.guardian = self.Guardian.objects.create(
            school=self.school, full_name="Parent Example",
            email="parent@family.test", relationship="Mother",
        )
        self.headers = {"HTTP_X_SCHOOL_ID": str(self.school.pk)}

    def test_admin_can_link_only_the_unique_matching_account_and_audit_it(self):
        from .models import AuditEvent
        self.client.force_authenticate(user=self.admin)
        response = self.client.post(
            f"/api/guardians/{self.guardian.pk}/link-account/",
            {"confirm_identity": True},
            format="json", **self.headers,
        )
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["linked"])
        self.guardian.refresh_from_db()
        self.assertEqual(self.guardian.user, self.guardian_user)
        membership = SchoolMembership.objects.get(
            user=self.guardian_user, school=self.school
        )
        self.assertEqual(membership.role, SchoolMembership.Role.GUARDIAN)
        self.assertTrue(AuditEvent.objects.filter(
            school=self.school, actor=self.admin,
            action="guardian_account_linked", object_id=str(self.guardian.pk),
        ).exists())

    def test_account_link_requires_admin_identity_confirmation(self):
        self.client.force_authenticate(user=self.admin)
        response = self.client.post(
            f"/api/guardians/{self.guardian.pk}/link-account/",
            {"confirm_identity": False},
            format="json", **self.headers,
        )
        self.assertEqual(response.status_code, 400)
        self.guardian.refresh_from_db()
        self.assertIsNone(self.guardian.user_id)

    def test_account_link_rejects_existing_non_guardian_membership(self):
        SchoolMembership.objects.create(
            user=self.guardian_user, school=self.school,
            role=SchoolMembership.Role.TEACHER,
        )
        self.client.force_authenticate(user=self.admin)
        response = self.client.post(
            f"/api/guardians/{self.guardian.pk}/link-account/",
            {"confirm_identity": True},
            format="json", **self.headers,
        )
        self.assertEqual(response.status_code, 409)
        self.guardian.refresh_from_db()
        self.assertIsNone(self.guardian.user_id)

    def test_guardian_portal_returns_only_linked_children_and_permitted_updates(self):
        from .models import AuditEvent
        self.guardian.user = self.guardian_user
        self.guardian.save(update_fields=["user", "updated_at"])
        SchoolMembership.objects.create(
            user=self.guardian_user, school=self.school,
            role=SchoolMembership.Role.GUARDIAN,
        )
        self.StudentGuardian.objects.create(
            school=self.school, student=self.student, guardian=self.guardian,
            is_primary=True, receives_academic_updates=True,
        )
        self.AttendanceRecord.objects.create(
            school=self.school, student=self.student, school_class=self.school_class,
            attendance_date="2026-12-01", status="present",
        )
        self.AttendanceRecord.objects.create(
            school=self.school, student=self.student, school_class=self.school_class,
            attendance_date="2026-12-02", status="absent",
        )
        self.SchoolAnnouncement.objects.create(
            school=self.school, title="Family meeting",
            message="Meeting details for families.",
            audience="parents_guardians", status="published",
            published_at=timezone.now(),
        )
        self.SchoolAnnouncement.objects.create(
            school=self.school, title="Student-only notice",
            message="Not for guardians.",
            audience="students", status="published",
            published_at=timezone.now(),
        )
        self.client.force_authenticate(user=self.guardian_user)
        response = self.client.get("/api/guardian-portal/", **self.headers)
        self.assertEqual(response.status_code, 200)
        self.assertEqual([row["id"] for row in response.data["children"]], [str(self.student.pk)])
        attendance = response.data["children"][0]["attendance"]
        self.assertEqual(attendance["total_sessions"], 2)
        self.assertEqual(attendance["present"], 1)
        self.assertEqual(attendance["absent"], 1)
        self.assertEqual(attendance["attendance_rate"], 50.0)
        self.assertEqual(
            [row["title"] for row in response.data["announcements"]],
            ["Family meeting"],
        )
        self.assertNotIn(
            str(self.unlinked_student.pk),
            [row["id"] for row in response.data["children"]],
        )

    def test_guardian_portal_includes_only_linked_child_fee_statements(self):
        from .models import FeeInvoice, FeePayment
        self.guardian.user = self.guardian_user
        self.guardian.save(update_fields=["user", "updated_at"])
        SchoolMembership.objects.create(
            user=self.guardian_user, school=self.school,
            role=SchoolMembership.Role.GUARDIAN,
        )
        self.StudentGuardian.objects.create(
            school=self.school, student=self.student, guardian=self.guardian,
            receives_academic_updates=True,
        )
        linked_invoice = FeeInvoice.objects.create(
            school=self.school, student=self.student, invoice_number="FEE-001",
            description="Term tuition", amount_due="1000.00",
            due_date="2026-12-20", status="part_paid",
        )
        FeePayment.objects.create(
            school=self.school, invoice=linked_invoice, amount="400.00",
            paid_on="2026-12-01", method="bank", reference="BANK-001",
        )
        FeeInvoice.objects.create(
            school=self.school, student=self.unlinked_student, invoice_number="FEE-002",
            description="Other learner tuition", amount_due="2000.00",
            due_date="2026-12-20", status="issued",
        )
        self.client.force_authenticate(user=self.guardian_user)
        response = self.client.get("/api/guardian-portal/", **self.headers)
        self.assertEqual(response.status_code, 200)
        child = response.data["children"][0]
        self.assertEqual(len(child["fee_invoices"]), 1)
        invoice = child["fee_invoices"][0]
        self.assertEqual(invoice["invoice_number"], "FEE-001")
        self.assertEqual(invoice["amount_paid"], "400.00")
        self.assertEqual(invoice["balance"], "600.00")
        self.assertEqual(len(invoice["payments"]), 1)
        self.assertNotIn(
            "FEE-002",
            [item["invoice_number"] for item in child["fee_invoices"]],
        )

    def test_guardian_portal_honours_academic_update_preference(self):
        self.guardian.user = self.guardian_user
        self.guardian.save(update_fields=["user", "updated_at"])
        SchoolMembership.objects.create(
            user=self.guardian_user, school=self.school,
            role=SchoolMembership.Role.GUARDIAN,
        )
        self.StudentGuardian.objects.create(
            school=self.school, student=self.student, guardian=self.guardian,
            receives_academic_updates=False,
        )
        self.client.force_authenticate(user=self.guardian_user)
        response = self.client.get("/api/guardian-portal/", **self.headers)
        self.assertEqual(response.status_code, 200)
        child = response.data["children"][0]
        self.assertFalse(child["academic_updates_enabled"])
        self.assertIsNone(child["attendance"])

    def test_unlinked_guardian_membership_cannot_access_family_records(self):
        SchoolMembership.objects.create(
            user=self.other_user, school=self.school,
            role=SchoolMembership.Role.GUARDIAN,
        )
        self.client.force_authenticate(user=self.other_user)
        response = self.client.get("/api/guardian-portal/", **self.headers)
        self.assertEqual(response.status_code, 403)

    def test_teacher_cannot_use_guardian_account_link_endpoint(self):
        teacher = User.objects.create_user(
            username="family-teacher", email="teacher@family.test",
            password="test-password-123",
        )
        SchoolMembership.objects.create(
            user=teacher, school=self.school, role=SchoolMembership.Role.TEACHER
        )
        self.client.force_authenticate(user=teacher)
        response = self.client.post(
            f"/api/guardians/{self.guardian.pk}/link-account/",
            {"confirm_identity": True},
            format="json", **self.headers,
        )
        self.assertEqual(response.status_code, 403)


class AcademicProgressTests(APITestCase):
    def setUp(self):
        cache.clear()
        from .models import (
            AcademicYear, Assessment, ClassSubject, Guardian, GradeEntry,
            SchoolClass, StudentGuardian, Subject,
        )
        self.AcademicYear = AcademicYear
        self.Assessment = Assessment
        self.ClassSubject = ClassSubject
        self.Guardian = Guardian
        self.GradeEntry = GradeEntry
        self.SchoolClass = SchoolClass
        self.StudentGuardian = StudentGuardian
        self.Subject = Subject

        self.admin = User.objects.create_user(
            username="academic-admin", password="test-password-123"
        )
        self.teacher = User.objects.create_user(
            username="academic-teacher", password="test-password-123"
        )
        self.guardian_user = User.objects.create_user(
            username="academic-guardian", password="test-password-123"
        )
        self.school = School.objects.create(name="Academic Academy", slug="academic-academy")
        SchoolMembership.objects.create(user=self.admin, school=self.school, role="admin")
        SchoolMembership.objects.create(user=self.teacher, school=self.school, role="teacher")
        SchoolMembership.objects.create(user=self.guardian_user, school=self.school, role="guardian")
        self.year = AcademicYear.objects.create(
            school=self.school, name="2026-2027",
            starts_on="2026-08-01", ends_on="2027-06-30", is_current=True,
        )
        self.school_class = SchoolClass.objects.create(
            school=self.school, name="Grade 8 A", grade_level="8",
            section="A", academic_year=self.year,
        )
        self.subject = Subject.objects.create(school=self.school, name="Mathematics", code="MATH")
        self.assignment = ClassSubject.objects.create(
            school=self.school, school_class=self.school_class,
            subject=self.subject, teacher=self.teacher,
        )
        self.student = Student.objects.create(
            school=self.school, admission_number="A-001",
            first_name="Amina", last_name="Example",
            grade="Grade 8", section="A",
        )
        self.second_student = Student.objects.create(
            school=self.school, admission_number="A-002",
            first_name="Bilal", last_name="Example",
            grade="Grade 8", section="A",
        )
        self.outside_student = Student.objects.create(
            school=self.school, admission_number="A-003",
            first_name="Sara", last_name="Example",
            grade="Grade 9", section="B",
        )
        self.guardian = Guardian.objects.create(
            school=self.school, full_name="Guardian Example",
            email="guardian@academic.test", user=self.guardian_user,
        )
        self.StudentGuardian.objects.create(
            school=self.school, student=self.student, guardian=self.guardian,
            receives_academic_updates=True,
        )
        self.StudentGuardian.objects.create(
            school=self.school, student=self.second_student, guardian=self.guardian,
            receives_academic_updates=False,
        )
        self.assessment = self.Assessment.objects.create(
            school=self.school, title="Unit 1 Test",
            class_subject=self.assignment, assessment_date="2026-10-10",
            maximum_score="10", weight_percent="40",
        )
        self.headers = {"HTTP_X_SCHOOL_ID": str(self.school.pk)}

    def test_teacher_student_directory_only_includes_active_students_in_assigned_classes(self):
        from .models import ClassEnrollment
        ClassEnrollment.objects.create(
            school=self.school, student=self.student,
            school_class=self.school_class, enrolled_on=timezone.localdate(),
        )
        self.client.force_authenticate(user=self.teacher)
        response = self.client.get("/api/students/", **self.headers)
        self.assertEqual(response.status_code, 200)
        visible_ids = {row["id"] for row in response.data["results"]}
        self.assertIn(str(self.student.pk), visible_ids)
        self.assertNotIn(str(self.outside_student.pk), visible_ids)

    def test_teacher_can_add_guardian_for_assigned_student_only(self):
        from .models import ClassEnrollment
        ClassEnrollment.objects.create(
            school=self.school, student=self.student,
            school_class=self.school_class, enrolled_on=timezone.localdate(),
        )
        self.client.force_authenticate(user=self.teacher)
        allowed = self.client.post(
            "/api/guardians/",
            {
                "full_name": "Amina's Guardian",
                "email": "amina.guardian@example.test",
                "phone": "+1 555 0100",
                "relationship": "Mother",
                "student_id": str(self.student.pk),
            },
            format="json", **self.headers,
        )
        self.assertEqual(allowed.status_code, 201, allowed.data)
        self.assertEqual(self.StudentGuardian.objects.filter(
            student=self.student, guardian__email="amina.guardian@example.test"
        ).count(), 1)

        denied = self.client.post(
            "/api/guardians/",
            {
                "full_name": "Outside Guardian",
                "email": "outside.guardian@example.test",
                "relationship": "Father",
                "student_id": str(self.outside_student.pk),
            },
            format="json", **self.headers,
        )
        self.assertEqual(denied.status_code, 400)
        self.assertFalse(self.Guardian.objects.filter(email="outside.guardian@example.test").exists())

    def test_teacher_cannot_link_existing_guardian_to_unassigned_student(self):
        from .models import ClassEnrollment
        ClassEnrollment.objects.create(
            school=self.school, student=self.student,
            school_class=self.school_class, enrolled_on=timezone.localdate(),
        )
        self.client.force_authenticate(user=self.teacher)
        response = self.client.post(
            "/api/student-guardians/",
            {"student": str(self.outside_student.pk), "guardian": str(self.guardian.pk)},
            format="json", **self.headers,
        )
        self.assertEqual(response.status_code, 403)
        self.assertFalse(self.StudentGuardian.objects.filter(
            student=self.outside_student, guardian=self.guardian
        ).exists())

    def test_teacher_can_save_complete_gradebook_and_audit_it(self):
        from .models import AuditEvent
        self.client.force_authenticate(user=self.teacher)
        response = self.client.post(
            "/api/grades/bulk/",
            {
                "assessment": str(self.assessment.pk),
                "records": [
                    {"student": str(self.student.pk), "score": "8", "feedback": "Good progress"},
                    {"student": str(self.second_student.pk), "score": "7", "feedback": ""},
                ],
            },
            format="json", **self.headers,
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["saved_count"], 2)
        self.assertEqual(self.GradeEntry.objects.filter(assessment=self.assessment).count(), 2)
        self.assertTrue(AuditEvent.objects.filter(
            school=self.school, actor=self.teacher, action="gradebook_saved",
        ).exists())

    def test_teacher_cannot_submit_gradebook_outside_assigned_campus(self):
        from .models import Campus, GradeEntry
        assigned_campus = Campus.objects.create(
            school=self.school, name="Central Campus", code="CENTRAL"
        )
        other_campus = Campus.objects.create(
            school=self.school, name="North Campus", code="NORTH"
        )
        SchoolMembership.objects.filter(
            user=self.teacher, school=self.school
        ).update(campus=assigned_campus)
        self.school_class.campus = other_campus
        self.school_class.save(update_fields=["campus"])

        self.client.force_authenticate(user=self.teacher)
        response = self.client.post(
            "/api/grades/bulk/",
            {
                "assessment": str(self.assessment.pk),
                "records": [{"student": str(self.student.pk), "score": "8"}],
            },
            format="json", **self.headers,
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(GradeEntry.objects.filter(assessment=self.assessment).count(), 0)

    def test_gradebook_rejects_out_of_range_score_without_partial_writes(self):
        self.client.force_authenticate(user=self.teacher)
        response = self.client.post(
            "/api/grades/bulk/",
            {
                "assessment": str(self.assessment.pk),
                "records": [
                    {"student": str(self.student.pk), "score": "8"},
                    {"student": str(self.second_student.pk), "score": "11"},
                ],
            },
            format="json", **self.headers,
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.GradeEntry.objects.filter(assessment=self.assessment).count(), 0)

    def test_gradebook_rejects_student_outside_assessment_class(self):
        self.client.force_authenticate(user=self.teacher)
        response = self.client.post(
            "/api/grades/bulk/",
            {
                "assessment": str(self.assessment.pk),
                "records": [{"student": str(self.outside_student.pk), "score": "6"}],
            },
            format="json", **self.headers,
        )
        self.assertEqual(response.status_code, 400)
        self.assertEqual(self.GradeEntry.objects.filter(assessment=self.assessment).count(), 0)

    def test_report_summary_uses_weighted_assessment_results(self):
        from .models import GradeEntry
        second = self.Assessment.objects.create(
            school=self.school, title="Unit 2 Test",
            class_subject=self.assignment, assessment_date="2026-11-10",
            maximum_score="20", weight_percent="60",
        )
        GradeEntry.objects.create(
            school=self.school, assessment=self.assessment,
            student=self.student, score="8",
        )
        GradeEntry.objects.create(
            school=self.school, assessment=second,
            student=self.student, score="15",
        )
        self.client.force_authenticate(user=self.admin)
        response = self.client.get("/api/report-cards/", **self.headers)
        self.assertEqual(response.status_code, 200)
        report = response.data["reports"][0]
        self.assertEqual(report["student"]["id"], str(self.student.pk))
        self.assertEqual(report["overall_percentage"], 77.0)
        self.assertFalse(response.data["is_official_report_card"])
        self.assertEqual(report["subjects"][0]["subject"], "Mathematics")

    def test_guardian_progress_summary_only_includes_linked_children_with_consent(self):
        from .models import GradeEntry
        GradeEntry.objects.create(
            school=self.school, assessment=self.assessment,
            student=self.student, score="8",
        )
        GradeEntry.objects.create(
            school=self.school, assessment=self.assessment,
            student=self.second_student, score="9",
        )
        self.client.force_authenticate(user=self.guardian_user)
        response = self.client.get("/api/report-cards/", **self.headers)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            [item["student"]["id"] for item in response.data["reports"]],
            [str(self.student.pk)],
        )

    def test_teacher_report_summary_is_limited_to_assigned_subjects(self):
        from .models import GradeEntry
        other_teacher = User.objects.create_user(
            username="other-academic-teacher", password="test-password-123"
        )
        SchoolMembership.objects.create(
            user=other_teacher, school=self.school, role="teacher"
        )
        GradeEntry.objects.create(
            school=self.school, assessment=self.assessment,
            student=self.student, score="8",
        )
        self.client.force_authenticate(user=other_teacher)
        response = self.client.get("/api/report-cards/", **self.headers)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["reports"], [])


    def test_teacher_cannot_read_another_teachers_assessments_or_grades(self):
        from .models import GradeEntry
        other_teacher = User.objects.create_user(
            username="separate-subject-teacher", password="test-password-123"
        )
        SchoolMembership.objects.create(
            user=other_teacher, school=self.school, role="teacher"
        )
        other_subject = self.Subject.objects.create(
            school=self.school, name="Physics", code="PHY"
        )
        other_assignment = self.ClassSubject.objects.create(
            school=self.school, school_class=self.school_class,
            subject=other_subject, teacher=other_teacher,
        )
        other_assessment = self.Assessment.objects.create(
            school=self.school, title="Physics Test",
            class_subject=other_assignment, assessment_date="2026-10-15",
            maximum_score="20", weight_percent="100",
        )
        GradeEntry.objects.create(
            school=self.school, assessment=other_assessment,
            student=self.student, score="16",
        )
        self.client.force_authenticate(user=self.teacher)
        assessment_rows = self.client.get("/api/assessments/", **self.headers)
        grade_rows = self.client.get("/api/grades/", **self.headers)
        class_subject_rows = self.client.get("/api/class-subjects/", **self.headers)
        self.assertEqual(assessment_rows.data["count"], 1)
        self.assertEqual(grade_rows.data["count"], 0)
        self.assertEqual(class_subject_rows.data["count"], 1)
        self.assertEqual(
            class_subject_rows.data["results"][0]["id"],
            str(self.assignment.pk),
        )

    def test_teacher_cannot_submit_marks_for_another_teachers_class(self):
        other_teacher = User.objects.create_user(
            username="unassigned-grade-teacher", password="test-password-123"
        )
        SchoolMembership.objects.create(
            user=other_teacher, school=self.school, role="teacher"
        )
        other_subject = self.Subject.objects.create(
            school=self.school, name="Chemistry", code="CHEM"
        )
        other_assignment = self.ClassSubject.objects.create(
            school=self.school, school_class=self.school_class,
            subject=other_subject, teacher=other_teacher,
        )
        other_assessment = self.Assessment.objects.create(
            school=self.school, title="Chemistry Test",
            class_subject=other_assignment, assessment_date="2026-10-20",
            maximum_score="10", weight_percent="100",
        )
        self.client.force_authenticate(user=self.teacher)
        response = self.client.post(
            "/api/grades/bulk/",
            {
                "assessment": str(other_assessment.pk),
                "records": [{"student": str(self.student.pk), "score": "8"}],
            },
            format="json", **self.headers,
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(self.GradeEntry.objects.filter(assessment=other_assessment).count(), 0)


    def _create_official_report_card_setup(self):
        self.client.force_authenticate(user=self.admin)
        period_response = self.client.post(
            "/api/academic-periods/",
            {
                "name": "Term 1",
                "academic_year": str(self.year.pk),
                "starts_on": "2026-08-01",
                "ends_on": "2026-12-20",
                "is_current": True,
            },
            format="json", **self.headers,
        )
        self.assertEqual(period_response.status_code, 201, period_response.data)
        self.period_id = period_response.data["id"]
        scale_response = self.client.post(
            "/api/grading-scales/",
            {
                "name": "Standard school scale",
                "is_default": True,
                "bands": [
                    {"grade": "F", "minimum_percent": "0", "maximum_percent": "50", "descriptor": "Needs improvement"},
                    {"grade": "D", "minimum_percent": "50", "maximum_percent": "60"},
                    {"grade": "C", "minimum_percent": "60", "maximum_percent": "70"},
                    {"grade": "B", "minimum_percent": "70", "maximum_percent": "80"},
                    {"grade": "A", "minimum_percent": "80", "maximum_percent": "100", "grade_point": "4.00"},
                ],
            },
            format="json", **self.headers,
        )
        self.assertEqual(scale_response.status_code, 201, scale_response.data)
        self.scale_id = scale_response.data["id"]
        self.GradeEntry.objects.create(
            school=self.school, assessment=self.assessment,
            student=self.student, score="8",
        )
        self.GradeEntry.objects.create(
            school=self.school, assessment=self.assessment,
            student=self.second_student, score="6",
        )
        generate = self.client.post(
            "/api/official-report-cards/",
            {
                "school_class": str(self.school_class.pk),
                "academic_period": self.period_id,
                "grading_scale": self.scale_id,
            },
            format="json", **self.headers,
        )
        self.assertEqual(generate.status_code, 201, generate.data)
        self.assertEqual(generate.data["created_count"], 2)
        return generate

    def test_official_report_cards_are_snapshotted_and_generation_is_idempotent(self):
        from .models import ReportCard
        self._create_official_report_card_setup()
        cards = ReportCard.objects.filter(school=self.school, academic_period_id=self.period_id)
        self.assertEqual(cards.count(), 2)
        first = cards.get(student=self.student)
        self.assertEqual(str(first.overall_percentage), "80.00")
        self.assertEqual(first.overall_grade, "A")
        self.assertEqual(first.subjects.count(), 1)
        self.assertEqual(first.subjects.first().grade_label, "A")
        grade_entry = self.GradeEntry.objects.get(assessment=self.assessment, student=self.student)
        grade_entry.score = "5"
        grade_entry.save(update_fields=["score", "updated_at"])
        first.refresh_from_db()
        self.assertEqual(str(first.overall_percentage), "80.00")
        self.client.force_authenticate(user=self.admin)
        repeated = self.client.post(
            "/api/official-report-cards/",
            {
                "school_class": str(self.school_class.pk),
                "academic_period": self.period_id,
                "grading_scale": self.scale_id,
            },
            format="json", **self.headers,
        )
        self.assertEqual(repeated.status_code, 201)
        self.assertEqual(repeated.data["created_count"], 0)
        self.assertEqual(repeated.data["existing_count"], 2)

    def test_grading_scale_rejects_gaps_and_period_must_fit_academic_year(self):
        self.client.force_authenticate(user=self.admin)
        bad_scale = self.client.post(
            "/api/grading-scales/",
            {
                "name": "Broken scale",
                "bands": [
                    {"grade": "F", "minimum_percent": "0", "maximum_percent": "49"},
                    {"grade": "A", "minimum_percent": "50", "maximum_percent": "100"},
                ],
            },
            format="json", **self.headers,
        )
        self.assertEqual(bad_scale.status_code, 400)
        bad_period = self.client.post(
            "/api/academic-periods/",
            {
                "name": "Outside year",
                "academic_year": str(self.year.pk),
                "starts_on": "2027-07-01",
                "ends_on": "2027-08-01",
            },
            format="json", **self.headers,
        )
        self.assertEqual(bad_period.status_code, 400)
        valid_period = self.client.post(
            "/api/academic-periods/",
            {
                "name": "Term 1",
                "academic_year": str(self.year.pk),
                "starts_on": "2026-08-01",
                "ends_on": "2026-12-20",
            },
            format="json", **self.headers,
        )
        self.assertEqual(valid_period.status_code, 201)
        overlapping_period = self.client.post(
            "/api/academic-periods/",
            {
                "name": "Overlapping Term",
                "academic_year": str(self.year.pk),
                "starts_on": "2026-12-01",
                "ends_on": "2027-02-01",
            },
            format="json", **self.headers,
        )
        self.assertEqual(overlapping_period.status_code, 409)

    def test_official_report_card_requires_two_person_approval_and_guardian_publication(self):
        from .models import ReportCard
        self._create_official_report_card_setup()
        card = ReportCard.objects.get(student=self.student, academic_period_id=self.period_id)
        self.client.force_authenticate(user=self.admin)
        submit = self.client.post(
            f"/api/official-report-cards/{card.pk}/transition/",
            {"action": "submit"}, format="json", **self.headers,
        )
        self.assertEqual(submit.status_code, 200, submit.data)
        self.assertEqual(submit.data["status"], "submitted")
        same_person = self.client.post(
            f"/api/official-report-cards/{card.pk}/transition/",
            {"action": "approve", "principal_comment": "Reviewed"},
            format="json", **self.headers,
        )
        self.assertEqual(same_person.status_code, 403)

        second_admin = User.objects.create_user(
            username="independent-report-approver", password="test-password-123"
        )
        SchoolMembership.objects.create(
            user=second_admin, school=self.school, role=SchoolMembership.Role.ADMIN
        )
        self.client.force_authenticate(user=second_admin)
        approve = self.client.post(
            f"/api/official-report-cards/{card.pk}/transition/",
            {"action": "approve", "principal_comment": "Reviewed and approved."},
            format="json", **self.headers,
        )
        self.assertEqual(approve.status_code, 200, approve.data)
        self.assertEqual(approve.data["status"], "approved")

        self.client.force_authenticate(user=self.admin)
        publish = self.client.post(
            f"/api/official-report-cards/{card.pk}/transition/",
            {"action": "publish"}, format="json", **self.headers,
        )
        self.assertEqual(publish.status_code, 200, publish.data)
        self.assertEqual(publish.data["status"], "published")

        self.client.force_authenticate(user=self.guardian_user)
        portal = self.client.get("/api/official-report-cards/", **self.headers)
        self.assertEqual(portal.status_code, 200)
        self.assertEqual([item["student"]["id"] for item in portal.data["cards"]], [str(self.student.pk)])
        self.assertEqual(portal.data["cards"][0]["status"], "published")
        self.assertEqual(portal.data["cards"][0]["principal_comment"], "Reviewed and approved.")

    def test_teacher_subject_comments_are_limited_to_assigned_subjects_and_draft_cards(self):
        from .models import ReportCard
        self._create_official_report_card_setup()
        card = ReportCard.objects.get(student=self.student, academic_period_id=self.period_id)
        row = card.subjects.get(class_subject=self.assignment)
        self.client.force_authenticate(user=self.teacher)
        comment = self.client.patch(
            f"/api/official-report-cards/{card.pk}/subjects/{row.pk}/comment/",
            {"teacher_comment": "A thoughtful and consistent effort."},
            format="json", **self.headers,
        )
        self.assertEqual(comment.status_code, 200, comment.data)
        self.assertEqual(row.__class__.objects.get(pk=row.pk).teacher_comment, "A thoughtful and consistent effort.")

        other_teacher = User.objects.create_user(
            username="unassigned-comment-teacher", password="test-password-123"
        )
        SchoolMembership.objects.create(
            user=other_teacher, school=self.school, role=SchoolMembership.Role.TEACHER
        )
        self.client.force_authenticate(user=other_teacher)
        denied = self.client.patch(
            f"/api/official-report-cards/{card.pk}/subjects/{row.pk}/comment/",
            {"teacher_comment": "Not assigned."},
            format="json", **self.headers,
        )
        self.assertEqual(denied.status_code, 403)

    def test_guardian_cannot_read_unpublished_official_report_cards(self):
        from .models import ReportCard
        self._create_official_report_card_setup()
        self.client.force_authenticate(user=self.guardian_user)
        response = self.client.get("/api/official-report-cards/", **self.headers)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["cards"], [])


    def test_teacher_cannot_create_academic_periods_scales_or_official_cards(self):
        self.client.force_authenticate(user=self.teacher)
        period = self.client.post(
            "/api/academic-periods/",
            {
                "name": "Teacher-created term",
                "academic_year": str(self.year.pk),
                "starts_on": "2026-08-01",
                "ends_on": "2026-12-20",
            },
            format="json", **self.headers,
        )
        self.assertEqual(period.status_code, 403)
        scale = self.client.post(
            "/api/grading-scales/",
            {
                "name": "Teacher-created scale",
                "bands": [
                    {"grade": "F", "minimum_percent": 0, "maximum_percent": 50},
                    {"grade": "A", "minimum_percent": 50, "maximum_percent": 100},
                ],
            },
            format="json", **self.headers,
        )
        self.assertEqual(scale.status_code, 403)
        cards = self.client.post(
            "/api/official-report-cards/",
            {
                "school_class": str(self.school_class.pk),
                "academic_period": "00000000-0000-0000-0000-000000000000",
                "grading_scale": "00000000-0000-0000-0000-000000000000",
            },
            format="json", **self.headers,
        )
        self.assertEqual(cards.status_code, 403)


class CampusAndStaffAdministrationTests(APITestCase):
    def setUp(self):
        self.owner = User.objects.create_user(username="campus-owner", password="test-password-123")
        self.teacher = User.objects.create_user(username="campus-teacher", password="test-password-123")
        self.other_admin = User.objects.create_user(username="other-campus-admin", password="test-password-123")
        self.school = School.objects.create(name="Campus Test School", slug="campus-test-school")
        self.other_school = School.objects.create(name="Another School", slug="another-campus-school")
        SchoolMembership.objects.create(user=self.owner, school=self.school, role=SchoolMembership.Role.OWNER)
        SchoolMembership.objects.create(user=self.teacher, school=self.school, role=SchoolMembership.Role.TEACHER)
        SchoolMembership.objects.create(user=self.other_admin, school=self.other_school, role=SchoolMembership.Role.ADMIN)
        self.headers = {"HTTP_X_SCHOOL_ID": str(self.school.pk)}
        self.client.force_authenticate(user=self.owner)

    def test_owner_can_create_campus_and_staff_can_be_assigned_to_it(self):
        campus = self.client.post(
            "/api/campuses/",
            {"name": "Central Campus", "code": "CENTRAL", "city": "Karachi", "country": "Pakistan", "is_main": True},
            format="json", **self.headers,
        )
        self.assertEqual(campus.status_code, 201, campus.data)
        staff = self.client.post(
            "/api/staff/",
            {"employee_number": "EMP-001", "full_name": "Example Teacher", "email": "teacher@example.edu",
             "department": "Science", "job_title": "Science Teacher", "campus": campus.data["id"]},
            format="json", **self.headers,
        )
        self.assertEqual(staff.status_code, 201, staff.data)
        self.assertEqual(str(staff.data["campus"]), campus.data["id"])

    def test_campus_codes_are_unique_within_a_school(self):
        payload = {"name": "Central", "code": "CENTRAL", "is_main": True}
        self.assertEqual(self.client.post("/api/campuses/", payload, format="json", **self.headers).status_code, 201)
        duplicate = self.client.post(
            "/api/campuses/", {"name": "Second", "code": "CENTRAL"},
            format="json", **self.headers,
        )
        self.assertEqual(duplicate.status_code, 400)

    def test_school_can_have_only_one_main_campus(self):
        self.client.post(
            "/api/campuses/", {"name": "Central", "code": "CENTRAL", "is_main": True},
            format="json", **self.headers,
        )
        duplicate_main = self.client.post(
            "/api/campuses/", {"name": "North", "code": "NORTH", "is_main": True},
            format="json", **self.headers,
        )
        self.assertEqual(duplicate_main.status_code, 400)

    def test_staff_cannot_be_assigned_to_another_schools_campus(self):
        from .models import Campus
        campus = Campus.objects.create(school=self.other_school, name="External", code="EXT")
        response = self.client.post(
            "/api/staff/",
            {"employee_number": "EMP-002", "full_name": "Example Person",
             "job_title": "Administrator", "campus": str(campus.pk)},
            format="json", **self.headers,
        )
        self.assertEqual(response.status_code, 400)

    def test_teacher_cannot_manage_campuses_or_staff_register(self):
        self.client.force_authenticate(user=self.teacher)
        campus = self.client.get("/api/campuses/", **self.headers)
        staff = self.client.post(
            "/api/staff/",
            {"employee_number": "EMP-003", "full_name": "Blocked", "job_title": "Teacher"},
            format="json", **self.headers,
        )
        self.assertEqual(campus.status_code, 200)
        self.assertEqual(staff.status_code, 403)

    def test_staff_profile_deletion_is_audited_deactivation(self):
        from .models import StaffProfile, AuditEvent
        profile = StaffProfile.objects.create(
            school=self.school, employee_number="EMP-004",
            full_name="Archive Candidate", job_title="Teacher",
        )
        response = self.client.delete(f"/api/staff/{profile.pk}/", **self.headers)
        self.assertEqual(response.status_code, 204)
        profile.refresh_from_db()
        self.assertFalse(profile.is_active)
        self.assertTrue(AuditEvent.objects.filter(
            school=self.school, actor=self.owner, action="staff_profile_deactivated",
            object_id=str(profile.pk),
        ).exists())

    def test_owner_can_create_department_and_duplicate_code_is_rejected(self):
        first = self.client.post(
            "/api/departments/",
            {"name": "Science", "code": "SCI", "description": "Science faculty"},
            format="json", **self.headers,
        )
        self.assertEqual(first.status_code, 201, first.data)
        duplicate = self.client.post(
            "/api/departments/",
            {"name": "Another Science", "code": "SCI"},
            format="json", **self.headers,
        )
        self.assertEqual(duplicate.status_code, 400)

    @override_settings(
        EMAIL_HOST="localhost",
        EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
        DEFAULT_FROM_EMAIL="Northstar <accounts@example.test>",
    )
    def test_staff_invitation_activates_account_with_assigned_role_and_campus(self):
        from .models import Campus, StaffProfile, AccountActionToken
        mail.outbox = []
        campus = Campus.objects.create(school=self.school, name="Central", code="CENTRAL", is_main=True)
        profile = StaffProfile.objects.create(
            school=self.school, employee_number="EMP-INV-1",
            full_name="Invited Teacher", email="invite-teacher@example.edu",
            job_title="Teacher", campus=campus,
        )
        response = self.client.post(
            f"/api/staff/{profile.pk}/invite/", {"role": "teacher"},
            format="json", **self.headers,
        )
        self.assertEqual(response.status_code, 202, response.data)
        self.assertEqual(len(mail.outbox), 1)
        import re
        match = re.search(r"/api/staff-invitations/claim/([^/]+)/", mail.outbox[0].body)
        self.assertIsNotNone(match)
        raw_token = match.group(1)
        claim = self.client.post(
            f"/api/staff-invitations/claim/{raw_token}/",
            {"username": "invited-teacher", "password": "A-Strong-Test-Password-739!", "confirm_password": "A-Strong-Test-Password-739!"},
        )
        self.assertEqual(claim.status_code, 200)
        profile.refresh_from_db()
        self.assertIsNotNone(profile.user_id)
        membership = SchoolMembership.objects.get(user=profile.user, school=self.school)
        self.assertEqual(membership.role, SchoolMembership.Role.TEACHER)
        self.assertEqual(membership.campus_id, campus.pk)
        token = AccountActionToken.objects.get(purpose=AccountActionToken.Purpose.STAFF_INVITATION)
        self.assertIsNotNone(token.consumed_at)
        replay = self.client.post(
            f"/api/staff-invitations/claim/{raw_token}/",
            {"username": "another-user", "password": "A-Strong-Test-Password-739!", "confirm_password": "A-Strong-Test-Password-739!"},
        )
        self.assertEqual(replay.status_code, 200)
        self.assertFalse(User.objects.filter(username="another-user").exists())

    @override_settings(
        EMAIL_HOST="localhost",
        EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
        DEFAULT_FROM_EMAIL="Northstar <accounts@example.test>",
    )
    def test_only_owner_can_invite_another_administrator(self):
        from .models import StaffProfile
        profile = StaffProfile.objects.create(
            school=self.school, employee_number="EMP-INV-2",
            full_name="Future Admin", email="future-admin@example.edu",
            job_title="Administrator",
        )
        admin_user = User.objects.create_user(username="campus-admin", password="test-password-123")
        SchoolMembership.objects.create(user=admin_user, school=self.school, role=SchoolMembership.Role.ADMIN)
        self.client.force_authenticate(user=admin_user)
        response = self.client.post(
            f"/api/staff/{profile.pk}/invite/", {"role": "admin"},
            format="json", **self.headers,
        )
        self.assertEqual(response.status_code, 403)
        self.assertEqual(len(mail.outbox), 0)

    def test_teacher_class_list_is_limited_to_assigned_campus(self):
        from .models import Campus, AcademicYear, SchoolClass
        central = Campus.objects.create(school=self.school, name="Central", code="CENTRAL", is_main=True)
        north = Campus.objects.create(school=self.school, name="North", code="NORTH")
        year = AcademicYear.objects.create(
            school=self.school, name="2026-27",
            starts_on="2026-08-01", ends_on="2027-06-30", is_current=True,
        )
        SchoolClass.objects.create(
            school=self.school, name="Central Year 1", grade_level="1", section="A",
            academic_year=year, campus=central,
        )
        SchoolClass.objects.create(
            school=self.school, name="North Year 1", grade_level="1", section="B",
            academic_year=year, campus=north,
        )
        SchoolMembership.objects.filter(user=self.teacher, school=self.school).update(campus=central)
        self.client.force_authenticate(user=self.teacher)
        response = self.client.get("/api/classes/", **self.headers)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["name"], "Central Year 1")



class AuditEventAuthorizationTests(APITestCase):
    """Audit history is a privileged, read-only school resource."""

    def setUp(self):
        self.owner = User.objects.create_user(username="audit-owner", password="test-password-123")
        self.teacher = User.objects.create_user(username="audit-teacher", password="test-password-123")
        self.student = User.objects.create_user(username="audit-student", password="test-password-123")
        self.guardian = User.objects.create_user(username="audit-guardian", password="test-password-123")
        self.other_admin = User.objects.create_user(username="audit-other-admin", password="test-password-123")
        self.school = School.objects.create(name="Audit Academy", slug="audit-academy")
        self.other_school = School.objects.create(name="Other Audit Academy", slug="other-audit-academy")
        for user, role in (
            (self.owner, SchoolMembership.Role.OWNER),
            (self.teacher, SchoolMembership.Role.TEACHER),
            (self.student, SchoolMembership.Role.STUDENT),
            (self.guardian, SchoolMembership.Role.GUARDIAN),
        ):
            SchoolMembership.objects.create(user=user, school=self.school, role=role)
        SchoolMembership.objects.create(
            user=self.other_admin, school=self.other_school, role=SchoolMembership.Role.ADMIN
        )
        from .models import AuditEvent
        self.school_event = AuditEvent.objects.create(
            school=self.school, actor=self.owner, action="created",
            object_type="Student", object_id="fictional-001",
            details={"reference": "DEMO-001"},
        )
        self.other_event = AuditEvent.objects.create(
            school=self.other_school, actor=self.other_admin, action="updated",
            object_type="Student", object_id="fictional-002",
            details={"reference": "OTHER-001"},
        )
        self.url = "/api/audit-events/"
        self.headers = {"HTTP_X_SCHOOL_ID": str(self.school.pk)}

    def test_school_owner_can_read_only_the_active_schools_audit_events(self):
        self.client.force_authenticate(user=self.owner)
        response = self.client.get(self.url, **self.headers)
        self.assertEqual(response.status_code, 200)
        returned_ids = {item["id"] for item in response.data["results"]}
        self.assertEqual(returned_ids, {str(self.school_event.pk)})
        self.assertNotIn(str(self.other_event.pk), returned_ids)

    def test_teacher_student_and_guardian_cannot_read_audit_history(self):
        for user in (self.teacher, self.student, self.guardian):
            with self.subTest(role=user.username):
                self.client.force_authenticate(user=user)
                response = self.client.get(self.url, **self.headers)
                self.assertEqual(response.status_code, 403)

    def test_audit_endpoint_rejects_writes(self):
        self.client.force_authenticate(user=self.owner)
        response = self.client.post(
            self.url,
            {"action": "tampered", "object_type": "Student", "object_id": "fictional-001"},
            format="json",
            **self.headers,
        )
        self.assertEqual(response.status_code, 405)

    def test_school_admin_without_membership_cannot_read_another_school_audit(self):
        self.client.force_authenticate(user=self.other_admin)
        response = self.client.get(self.url, **self.headers)
        self.assertEqual(response.status_code, 403)



class AcademicRegisterOrderingTests(TestCase):
    """Academic API collections must have deterministic default ordering."""

    def test_class_subject_ordering_is_stable_and_school_scoped(self):
        self.assertEqual(
            ClassSubject._meta.ordering,
            ["school_id", "school_class_id", "subject_id", "pk"],
        )
        self.assertTrue(ClassSubject.objects.all().ordered)

    def test_grade_entry_ordering_is_stable_and_school_scoped(self):
        self.assertEqual(
            GradeEntry._meta.ordering,
            ["school_id", "assessment_id", "student_id", "pk"],
        )
        self.assertTrue(GradeEntry.objects.all().ordered)
