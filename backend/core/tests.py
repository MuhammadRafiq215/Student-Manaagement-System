from django.contrib.auth import get_user_model
from django.core.cache import cache
from rest_framework.test import APITestCase

from .models import GuardianStudentLink, School, SchoolMembership, Student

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
        self.student = Student.objects.create(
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
        response = self.client.delete(
            f"/api/students/{self.student.id}/",
            HTTP_X_SCHOOL_ID=str(self.school.id),
        )
        self.assertEqual(response.status_code, 405)
        self.assertTrue(Student.objects.filter(pk=self.student.pk).exists())

    def test_non_admin_cannot_create_students(self):
        SchoolMembership.objects.filter(user=self.user, school=self.school).update(role="teacher")
        response = self.client.post(
            "/api/students/",
            {"admission_number": "N-002", "first_name": "Sam", "last_name": "Example"},
            format="json",
            HTTP_X_SCHOOL_ID=str(self.school.id),
        )
        self.assertEqual(response.status_code, 403)

    def test_student_can_only_see_own_profile(self):
        own_account = User.objects.create_user(username="student-one", password="test-password-123")
        another_account = User.objects.create_user(username="student-two", password="test-password-123")
        SchoolMembership.objects.create(user=own_account, school=self.school, role="student")
        SchoolMembership.objects.create(user=another_account, school=self.school, role="student")
        self.student.user = own_account
        self.student.save(update_fields=["user"])
        Student.objects.create(
            school=self.school, user=another_account, admission_number="N-002",
            first_name="Bilal", last_name="Example",
        )
        self.client.force_authenticate(user=own_account)
        response = self.client.get("/api/students/", HTTP_X_SCHOOL_ID=str(self.school.id))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["admission_number"], "N-001")

    def test_guardian_can_only_see_linked_students(self):
        guardian = User.objects.create_user(username="guardian-one", password="test-password-123")
        unrelated_guardian = User.objects.create_user(username="guardian-two", password="test-password-123")
        SchoolMembership.objects.create(user=guardian, school=self.school, role="guardian")
        SchoolMembership.objects.create(user=unrelated_guardian, school=self.school, role="guardian")
        second_student = Student.objects.create(
            school=self.school, admission_number="N-002",
            first_name="Bilal", last_name="Example",
        )
        GuardianStudentLink.objects.create(
            school=self.school, student=self.student, guardian=guardian, relationship="mother",
        )
        self.client.force_authenticate(user=guardian)
        response = self.client.get("/api/students/", HTTP_X_SCHOOL_ID=str(self.school.id))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["admission_number"], "N-001")

    def test_inactive_guardian_link_grants_no_access(self):
        guardian = User.objects.create_user(username="guardian-inactive", password="test-password-123")
        SchoolMembership.objects.create(user=guardian, school=self.school, role="guardian")
        link = GuardianStudentLink.objects.create(
            school=self.school, student=self.student, guardian=guardian,
        )
        link.is_active = False
        link.save()
        self.client.force_authenticate(user=guardian)
        response = self.client.get("/api/students/", HTTP_X_SCHOOL_ID=str(self.school.id))
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["count"], 0)

    def test_token_endpoint_rate_limits_login_attempts(self):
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
