import re
from datetime import date, timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import override_settings
from django.utils import timezone
from rest_framework.test import APITestCase

from .models import (
    AcademicYear, Assignment, ClassEnrollment, ClassSubject, School,
    SchoolClass, SchoolMembership, Student, Subject,
)

User = get_user_model()


@override_settings(
    EMAIL_HOST="localhost",
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    DEFAULT_FROM_EMAIL="Northstar <accounts@example.test>",
)
class AccountSecurityFlowTests(APITestCase):
    def setUp(self):
        mail.outbox = []

    def test_school_signup_requires_email_verification_before_login(self):
        response = self.client.post("/api/signup/", {
            "username": "pending-owner",
            "email": "pending@example.test",
            "password": "A-Strong-Test-Password-739!",
            "school_name": "Verified Academy",
        }, format="json")
        self.assertEqual(response.status_code, 202)
        user = User.objects.get(username="pending-owner")
        self.assertFalse(user.is_active)
        self.assertEqual(len(mail.outbox), 1)
        token = re.search(r"/api/account/verify/([^/]+)/", mail.outbox[0].body).group(1)
        preview = self.client.get(f"/api/account/verify/{token}/")
        self.assertEqual(preview.status_code, 200)
        user.refresh_from_db()
        self.assertFalse(user.is_active)
        verified = self.client.post(f"/api/account/verify/{token}/")
        self.assertEqual(verified.status_code, 200)
        user.refresh_from_db()
        self.assertTrue(user.is_active)
        self.assertEqual(self.client.post("/api/token/", {
            "username": "pending-owner", "password": "A-Strong-Test-Password-739!",
        }, format="json").status_code, 200)
        self.assertIn(b"invalid, expired or has already been used", self.client.post(f"/api/account/verify/{token}/").content)

    def test_unverified_school_owner_can_resend_a_single_use_verification_link(self):
        signup = self.client.post("/api/signup/", {
            "username": "resend-owner",
            "email": "resend@example.test",
            "password": "A-Strong-Test-Password-739!",
            "school_name": "Resend Academy",
        }, format="json")
        self.assertEqual(signup.status_code, 202)
        first_token = re.search(r"/api/account/verify/([^/]+)/", mail.outbox[0].body).group(1)
        resent = self.client.post("/api/account/verification/resend/", {
            "email": "resend@example.test",
        }, format="json")
        self.assertEqual(resent.status_code, 202)
        self.assertEqual(len(mail.outbox), 2)
        second_token = re.search(r"/api/account/verify/([^/]+)/", mail.outbox[1].body).group(1)
        self.assertIn(b"invalid, expired or has already been used", self.client.post(f"/api/account/verify/{first_token}/").content)
        self.assertEqual(self.client.post(f"/api/account/verify/{second_token}/").status_code, 200)

    def test_password_reset_is_one_time_and_revokes_existing_token(self):
        user = User.objects.create_user(username="reset-user", email="reset@example.test", password="Old-Password-739!")
        from rest_framework.authtoken.models import Token
        Token.objects.create(user=user)
        response = self.client.post("/api/account/password-reset/request/", {"email": user.email}, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(mail.outbox), 1)
        token = re.search(r"/api/account/password-reset/([^/]+)/", mail.outbox[0].body).group(1)
        self.assertEqual(self.client.get(f"/api/account/password-reset/{token}/").status_code, 200)
        changed = self.client.post(f"/api/account/password-reset/{token}/", {
            "password": "New-Strong-Password-739!",
            "confirm_password": "New-Strong-Password-739!",
        }, format="json")
        self.assertEqual(changed.status_code, 200)
        user.refresh_from_db()
        self.assertTrue(user.check_password("New-Strong-Password-739!"))
        self.assertFalse(Token.objects.filter(user=user).exists())
        repeated = self.client.post(f"/api/account/password-reset/{token}/", {
            "password": "Another-Strong-Password-739!",
            "confirm_password": "Another-Strong-Password-739!",
        }, format="json")
        self.assertIn(b"invalid, expired or has already been used", repeated.content)

    def test_student_invitation_creates_a_verified_linked_student_account(self):
        school = School.objects.create(name="Invite Academy", slug="invite-academy")
        owner = User.objects.create_user(username="invite-owner", password="Owner-Password-739!")
        SchoolMembership.objects.create(user=owner, school=school, role=SchoolMembership.Role.OWNER)
        student = Student.objects.create(
            school=school, admission_number="INV-001", first_name="Learner",
            last_name="Example", email="learner@example.test",
        )
        self.client.force_authenticate(user=owner)
        invited = self.client.post(
            f"/api/students/{student.pk}/invite/", {},
            format="json", HTTP_X_SCHOOL_ID=str(school.pk),
        )
        self.assertEqual(invited.status_code, 202)
        token = re.search(r"/api/student-invitations/claim/([^/]+)/", mail.outbox[0].body).group(1)
        self.client.force_authenticate(user=None)
        self.assertEqual(self.client.get(f"/api/student-invitations/claim/{token}/").status_code, 200)
        claimed = self.client.post(f"/api/student-invitations/claim/{token}/", {
            "username": "learner-login",
            "password": "Student-Strong-Password-739!",
            "confirm_password": "Student-Strong-Password-739!",
        }, format="json")
        self.assertEqual(claimed.status_code, 200)
        student.refresh_from_db()
        self.assertIsNotNone(student.user_id)
        membership = SchoolMembership.objects.get(user=student.user, school=school)
        self.assertEqual(membership.role, SchoolMembership.Role.STUDENT)
        self.assertTrue(student.user.check_password("Student-Strong-Password-739!"))
        duplicate = self.client.post(f"/api/student-invitations/claim/{token}/", {
            "username": "another-login", "password": "Student-Strong-Password-739!",
            "confirm_password": "Student-Strong-Password-739!",
        }, format="json")
        self.assertIn(b"invalid, expired or has already been used", duplicate.content)


class StudentLearningWorkflowTests(APITestCase):
    def setUp(self):
        self.school = School.objects.create(name="Learning Academy", slug="learning-academy")
        self.teacher = User.objects.create_user(username="subject-teacher", password="Teacher-Password-739!")
        self.student_user = User.objects.create_user(username="linked-learner", password="Student-Password-739!")
        SchoolMembership.objects.create(user=self.teacher, school=self.school, role=SchoolMembership.Role.TEACHER)
        SchoolMembership.objects.create(user=self.student_user, school=self.school, role=SchoolMembership.Role.STUDENT)
        self.student = Student.objects.create(
            school=self.school, admission_number="LRN-001", first_name="Amina",
            last_name="Example", user=self.student_user,
        )
        year = AcademicYear.objects.create(
            school=self.school, name="2026–27", starts_on=date(2026, 8, 1),
            ends_on=date(2027, 6, 30), is_current=True,
        )
        self.school_class = SchoolClass.objects.create(
            school=self.school, name="Grade 8 A", grade_level="8", section="A",
            academic_year=year,
        )
        subject = Subject.objects.create(school=self.school, name="Science")
        self.class_subject = ClassSubject.objects.create(
            school=self.school, school_class=self.school_class, subject=subject,
            teacher=self.teacher,
        )
        ClassEnrollment.objects.create(
            school=self.school, student=self.student, school_class=self.school_class,
            enrolled_on=date(2026, 8, 1), is_active=True,
        )
        self.headers = {"HTTP_X_SCHOOL_ID": str(self.school.pk)}

    def test_teacher_publishes_assignment_student_submits_and_teacher_grades(self):
        self.client.force_authenticate(user=self.teacher)
        created = self.client.post("/api/assignments/", {
            "class_subject": str(self.class_subject.pk),
            "title": "Science investigation",
            "instructions": "Explain your observation and conclusion.",
            "maximum_score": "20",
            "status": "published",
        }, format="json", **self.headers)
        self.assertEqual(created.status_code, 201)
        assignment_id = created.data["id"]

        self.client.force_authenticate(user=self.student_user)
        listed = self.client.get("/api/assignments/", **self.headers)
        self.assertEqual([row["id"] for row in listed.data], [assignment_id])
        submitted = self.client.post(
            f"/api/assignments/{assignment_id}/submissions/",
            {"response_text": "My observation and conclusion."},
            format="json", **self.headers,
        )
        self.assertEqual(submitted.status_code, 201)
        submission_id = submitted.data["id"]

        self.client.force_authenticate(user=self.teacher)
        graded = self.client.post(
            f"/api/assignments/{assignment_id}/submissions/{submission_id}/grade/",
            {"score": "18", "feedback": "Clear explanation."},
            format="json", **self.headers,
        )
        self.assertEqual(graded.status_code, 200)
        self.assertEqual(graded.data["score"], "18")

        self.client.force_authenticate(user=self.student_user)
        dashboard = self.client.get("/api/student-portal/", **self.headers)
        self.assertEqual(dashboard.status_code, 200)
        self.assertEqual(dashboard.data["student"]["admission_number"], "LRN-001")
        self.assertEqual(dashboard.data["assignments"][0]["submission"]["status"], "graded")
        self.assertEqual(dashboard.data["assignments"][0]["submission"]["feedback"], "Clear explanation.")

    def test_rubric_scores_are_validated_saved_and_visible_to_student(self):
        self.client.force_authenticate(user=self.teacher)
        created = self.client.post("/api/assignments/", {
            "class_subject": str(self.class_subject.pk), "title": "Rubric assessment",
            "instructions": "Explain your reasoning.", "maximum_score": "20",
            "status": "published",
            "rubric": [
                {"title": "Understanding", "maximum_points": "12"},
                {"title": "Explanation", "maximum_points": "8"},
            ],
        }, format="json", **self.headers)
        self.assertEqual(created.status_code, 201)
        assignment_id = created.data["id"]
        self.assertEqual(len(created.data["rubric"]), 2)

        self.client.force_authenticate(user=self.student_user)
        submitted = self.client.post(
            f"/api/assignments/{assignment_id}/submissions/",
            {"response_text": "A reasoned answer."}, format="json", **self.headers,
        )
        self.assertEqual(submitted.status_code, 201)
        submission_id = submitted.data["id"]

        self.client.force_authenticate(user=self.teacher)
        invalid = self.client.post(
            f"/api/assignments/{assignment_id}/submissions/{submission_id}/grade/",
            {"rubric_scores": [
                {"criterion_id": created.data["rubric"][0]["id"], "score": "13"},
                {"criterion_id": created.data["rubric"][1]["id"], "score": "7"},
            ]},
            format="json", **self.headers,
        )
        self.assertEqual(invalid.status_code, 400)

        graded = self.client.post(
            f"/api/assignments/{assignment_id}/submissions/{submission_id}/grade/",
            {"rubric_scores": [
                {"criterion_id": created.data["rubric"][0]["id"], "score": "10", "feedback": "Good understanding."},
                {"criterion_id": created.data["rubric"][1]["id"], "score": "7", "feedback": "Explain one more step."},
            ], "feedback": "A strong response."},
            format="json", **self.headers,
        )
        self.assertEqual(graded.status_code, 200)
        self.assertEqual(graded.data["score"], "17")
        self.assertEqual(len(graded.data["rubric_scores"]), 2)

        self.client.force_authenticate(user=self.student_user)
        dashboard = self.client.get("/api/student-portal/", **self.headers)
        self.assertEqual(dashboard.status_code, 200)
        result = dashboard.data["assignments"][0]["submission"]
        self.assertEqual(result["score"], "17.00")
        self.assertEqual(len(result["rubric_scores"]), 2)

    def test_rubric_points_must_equal_assignment_maximum(self):
        self.client.force_authenticate(user=self.teacher)
        response = self.client.post("/api/assignments/", {
            "class_subject": str(self.class_subject.pk), "title": "Invalid rubric",
            "maximum_score": "20",
            "rubric": [{"title": "Understanding", "maximum_points": "10"}],
            "status": "draft",
        }, format="json", **self.headers)
        self.assertEqual(response.status_code, 400)
        self.assertFalse(Assignment.objects.filter(title="Invalid rubric").exists())

    def test_late_submission_is_flagged_without_rejecting_work(self):
        self.client.force_authenticate(user=self.teacher)
        created = self.client.post("/api/assignments/", {
            "class_subject": str(self.class_subject.pk), "title": "Late work",
            "maximum_score": "10",
            "due_at": (timezone.now() - timedelta(days=1)).isoformat(),
            "status": "published",
        }, format="json", **self.headers)
        self.assertEqual(created.status_code, 201)
        self.client.force_authenticate(user=self.student_user)
        submitted = self.client.post(
            f'/api/assignments/{created.data["id"]}/submissions/',
            {"response_text": "Submitted after the deadline."},
            format="json", **self.headers,
        )
        self.assertEqual(submitted.status_code, 201)
        self.client.force_authenticate(user=self.teacher)
        rows = self.client.get(f'/api/assignments/{created.data["id"]}/submissions/', **self.headers)
        self.assertEqual(rows.status_code, 200)
        self.assertTrue(rows.data[0]["is_late"])

    def test_student_cannot_access_another_students_account_data(self):
        other = Student.objects.create(
            school=self.school, admission_number="LRN-002",
            first_name="Other", last_name="Learner",
        )
        self.client.force_authenticate(user=self.student_user)
        dashboard = self.client.get("/api/student-portal/", **self.headers)
        self.assertEqual(dashboard.status_code, 200)
        self.assertEqual(dashboard.data["student"]["id"], str(self.student.pk))
        self.assertNotEqual(dashboard.data["student"]["id"], str(other.pk))

    def test_teacher_cannot_create_assignment_for_another_teachers_subject(self):
        other_teacher = User.objects.create_user(username="other-teacher", password="Other-Password-739!")
        SchoolMembership.objects.create(user=other_teacher, school=self.school, role=SchoolMembership.Role.TEACHER)
        self.client.force_authenticate(user=other_teacher)
        response = self.client.post("/api/assignments/", {
            "class_subject": str(self.class_subject.pk),
            "title": "Not authorised", "maximum_score": "10", "status": "published",
        }, format="json", **self.headers)
        self.assertEqual(response.status_code, 403)
        self.assertFalse(Assignment.objects.filter(title="Not authorised").exists())


class ParentTeacherMessagingTests(APITestCase):
    def setUp(self):
        self.school = School.objects.create(name="Messaging Academy", slug="messaging-academy")
        self.teacher = User.objects.create_user(username="message-teacher", password="Teacher-Password-739!")
        self.guardian_user = User.objects.create_user(username="message-parent", password="Parent-Password-739!")
        self.other_guardian = User.objects.create_user(username="unrelated-parent", password="Parent-Password-739!")
        SchoolMembership.objects.create(user=self.teacher, school=self.school, role=SchoolMembership.Role.TEACHER)
        SchoolMembership.objects.create(user=self.guardian_user, school=self.school, role=SchoolMembership.Role.GUARDIAN)
        SchoolMembership.objects.create(user=self.other_guardian, school=self.school, role=SchoolMembership.Role.GUARDIAN)
        self.student = Student.objects.create(
            school=self.school, admission_number="MSG-001",
            first_name="Amina", last_name="Example",
        )
        guardian = __import__("core.models", fromlist=["Guardian"]).Guardian.objects.create(
            school=self.school, full_name="Parent Example",
            email="parent@example.test", user=self.guardian_user,
        )
        from .models import StudentGuardian
        StudentGuardian.objects.create(
            school=self.school, student=self.student, guardian=guardian,
            receives_academic_updates=True,
        )
        year = AcademicYear.objects.create(
            school=self.school, name="2026–27", starts_on=date(2026, 8, 1),
            ends_on=date(2027, 6, 30), is_current=True,
        )
        school_class = SchoolClass.objects.create(
            school=self.school, name="Grade 7 A", grade_level="7",
            section="A", academic_year=year,
        )
        subject = Subject.objects.create(school=self.school, name="English")
        ClassSubject.objects.create(
            school=self.school, school_class=school_class,
            subject=subject, teacher=self.teacher,
        )
        ClassEnrollment.objects.create(
            school=self.school, student=self.student, school_class=school_class,
            enrolled_on=date(2026, 8, 1), is_active=True,
        )
        self.headers = {"HTTP_X_SCHOOL_ID": str(self.school.pk)}

    def test_teacher_and_linked_guardian_can_exchange_private_messages(self):
        self.client.force_authenticate(user=self.teacher)
        sent = self.client.post("/api/family-messages/", {
            "student_id": str(self.student.pk),
            "recipient_id": str(self.guardian_user.pk),
            "message": "Please review the reading feedback.",
        }, format="json", **self.headers)
        self.assertEqual(sent.status_code, 201)

        self.client.force_authenticate(user=self.guardian_user)
        thread = self.client.get(
            f"/api/family-messages/?student_id={self.student.pk}", **self.headers
        )
        self.assertEqual(thread.status_code, 200)
        self.assertEqual(len(thread.data["messages"]), 1)
        self.assertEqual(thread.data["messages"][0]["message"], "Please review the reading feedback.")

        reply = self.client.post("/api/family-messages/", {
            "student_id": str(self.student.pk),
            "recipient_id": str(self.teacher.pk),
            "message": "Thank you for the update.",
        }, format="json", **self.headers)
        self.assertEqual(reply.status_code, 201)

    def test_unlinked_guardian_cannot_read_or_send_messages_for_student(self):
        self.client.force_authenticate(user=self.other_guardian)
        thread = self.client.get(
            f"/api/family-messages/?student_id={self.student.pk}", **self.headers
        )
        self.assertEqual(thread.status_code, 403)
        sent = self.client.post("/api/family-messages/", {
            "student_id": str(self.student.pk),
            "recipient_id": str(self.teacher.pk),
            "message": "This should not be allowed.",
        }, format="json", **self.headers)
        self.assertEqual(sent.status_code, 403)
