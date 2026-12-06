from django.contrib.auth import get_user_model
from django.core.cache import cache
from rest_framework.test import APITestCase

from .models import (
    AcademicYear, ClassEnrollment, ClassSubject, School, SchoolClass,
    SchoolMembership, Student, Subject,
)

User = get_user_model()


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

    def test_school_signup_creates_owner_and_school(self):
        cache.clear()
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
        self.assertEqual(response.status_code, 201)
        self.assertTrue(response.data["token"])
        owner = User.objects.get(username="new-owner")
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
        self.assertEqual(other_response.data["count"], 0)

    def test_school_owned_records_require_school_membership(self):
        response = self.client.get("/api/guardians/")
        self.assertEqual(response.status_code, 403)

    def test_cross_school_linked_records_are_rejected(self):
        from .models import Guardian
        other_student = Student.objects.create(
            school=self.other_school, admission_number="O-001",
            first_name="Other", last_name="Learner",
        )
        guardian = Guardian.objects.create(
            school=self.school, full_name="Parent Example", email="parent@example.com"
        )
        response = self.client.post(
            "/api/student-guardians/",
            {"student": str(other_student.id), "guardian": str(guardian.id)},
            format="json", HTTP_X_SCHOOL_ID=str(self.school.id),
        )
        self.assertEqual(response.status_code, 400)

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

    def test_teacher_can_write_attendance_only_for_assigned_enrolled_students(self):
        from .models import AttendanceRecord
        SchoolMembership.objects.filter(user=self.user, school=self.school).update(role="teacher")
        year = AcademicYear.objects.create(
            school=self.school, name="2026", starts_on="2026-01-01", ends_on="2026-12-31"
        )
        school_class = SchoolClass.objects.create(
            school=self.school, name="Grade 10 A", grade_level="10",
            section="A", academic_year=year,
        )
        subject = Subject.objects.create(school=self.school, name="Mathematics")
        ClassSubject.objects.create(
            school=self.school, school_class=school_class, subject=subject, teacher=self.user
        )
        student = Student.objects.get(school=self.school, admission_number="N-001")
        ClassEnrollment.objects.create(
            school=self.school, student=student, school_class=school_class, enrolled_on="2026-01-01"
        )
        attendance = self.client.post(
            "/api/attendance/",
            {"student": str(student.id), "school_class": str(school_class.id),
             "attendance_date": "2026-12-01", "status": "present"},
            format="json", HTTP_X_SCHOOL_ID=str(self.school.id),
        )
        self.assertEqual(attendance.status_code, 201)
        self.assertTrue(AttendanceRecord.objects.filter(student=student, school_class=school_class).exists())
        invoices = self.client.post(
            "/api/fee-invoices/",
            {"student": str(student.id), "invoice_number": "INV-1",
             "description": "Term fee", "amount_due": "1000.00",
             "due_date": "2026-12-15"},
            format="json", HTTP_X_SCHOOL_ID=str(self.school.id),
        )
        self.assertEqual(invoices.status_code, 403)

    def test_teacher_sees_only_assigned_classes(self):
        SchoolMembership.objects.filter(user=self.user, school=self.school).update(role="teacher")
        year = AcademicYear.objects.create(
            school=self.school, name="2027", starts_on="2027-01-01", ends_on="2027-12-31"
        )
        assigned = SchoolClass.objects.create(
            school=self.school, name="Grade 8 A", grade_level="8", section="A", academic_year=year,
        )
        unassigned = SchoolClass.objects.create(
            school=self.school, name="Grade 9 B", grade_level="9", section="B", academic_year=year,
        )
        subject = Subject.objects.create(school=self.school, name="Science")
        ClassSubject.objects.create(
            school=self.school, school_class=assigned, subject=subject, teacher=self.user
        )
        response = self.client.get("/api/classes/", HTTP_X_SCHOOL_ID=str(self.school.id))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["id"], str(assigned.id))
        self.assertNotEqual(response.data["results"][0]["id"], str(unassigned.id))

    def test_teacher_cannot_mark_attendance_for_unassigned_class(self):
        SchoolMembership.objects.filter(user=self.user, school=self.school).update(role="teacher")
        year = AcademicYear.objects.create(
            school=self.school, name="2028", starts_on="2028-01-01", ends_on="2028-12-31"
        )
        unassigned = SchoolClass.objects.create(
            school=self.school, name="Grade 6 C", grade_level="6", section="C", academic_year=year,
        )
        student = Student.objects.get(school=self.school, admission_number="N-001")
        response = self.client.post(
            "/api/attendance/",
            {"student": str(student.id), "school_class": str(unassigned.id),
             "attendance_date": "2026-12-02", "status": "present"},
            format="json", HTTP_X_SCHOOL_ID=str(self.school.id),
        )
        self.assertEqual(response.status_code, 403)


class HealthEndpointTests(APITestCase):
    def test_health_endpoint_is_public_and_reports_service(self):
        response = self.client.get("/health/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data, {"status": "ok", "service": "northstar-api"})
