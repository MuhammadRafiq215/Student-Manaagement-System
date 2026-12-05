from django.contrib.auth import get_user_model
from django.core.cache import cache
from rest_framework.test import APITestCase

from .models import School, SchoolMembership, Student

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
