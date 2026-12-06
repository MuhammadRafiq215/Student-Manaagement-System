from datetime import date, timedelta

from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.test import APITestCase

from .models import (
    AcademicYear,
    Assignment,
    AssignmentSubmission,
    AuditEvent,
    ClassEnrollment,
    ClassSubject,
    Guardian,
    School,
    SchoolClass,
    SchoolMembership,
    Student,
    StudentGuardian,
    Subject,
)

User = get_user_model()


class StudentPortfolioAPITests(APITestCase):
    def setUp(self):
        self.school = School.objects.create(name="Portfolio Academy", slug="portfolio-academy")
        self.student_user = User.objects.create_user(
            username="portfolio-student", password="test-password-123"
        )
        self.other_student_user = User.objects.create_user(
            username="portfolio-other", password="test-password-123"
        )
        self.teacher = User.objects.create_user(
            username="portfolio-teacher", password="test-password-123"
        )
        self.guardian_user = User.objects.create_user(
            username="portfolio-guardian", password="test-password-123"
        )
        for user, role in [
            (self.student_user, SchoolMembership.Role.STUDENT),
            (self.other_student_user, SchoolMembership.Role.STUDENT),
            (self.teacher, SchoolMembership.Role.TEACHER),
            (self.guardian_user, SchoolMembership.Role.GUARDIAN),
        ]:
            SchoolMembership.objects.create(user=user, school=self.school, role=role)

        self.year = AcademicYear.objects.create(
            school=self.school, name="2026-2027",
            starts_on=date(2026, 8, 1), ends_on=date(2027, 6, 30), is_current=True,
        )
        self.school_class = SchoolClass.objects.create(
            school=self.school, name="Grade 8 A", grade_level="8",
            section="A", academic_year=self.year,
        )
        self.subject = Subject.objects.create(school=self.school, name="Science")
        self.class_subject = ClassSubject.objects.create(
            school=self.school, school_class=self.school_class,
            subject=self.subject, teacher=self.teacher,
        )
        self.student = Student.objects.create(
            school=self.school, admission_number="P-001",
            first_name="Amina", last_name="Example", user=self.student_user,
            grade="Grade 8", section="A",
        )
        self.other_student = Student.objects.create(
            school=self.school, admission_number="P-002",
            first_name="Bilal", last_name="Example", user=self.other_student_user,
            grade="Grade 8", section="A",
        )
        ClassEnrollment.objects.create(
            school=self.school, student=self.student, school_class=self.school_class,
            enrolled_on=date(2026, 8, 1), is_active=True,
        )
        self.assignment = Assignment.objects.create(
            school=self.school, class_subject=self.class_subject,
            title="Science investigation", instructions="Explain your findings.",
            maximum_score="20", status=Assignment.Status.PUBLISHED,
            created_by=self.teacher, published_at=timezone.now(),
            due_at=timezone.now() + timedelta(days=2),
        )
        self.submission = AssignmentSubmission.objects.create(
            school=self.school, assignment=self.assignment, student=self.student,
            response_text="My investigation and evidence.",
            status=AssignmentSubmission.Status.GRADED, score="18",
            feedback="Clear reasoning and good use of evidence.",
            graded_by=self.teacher, graded_at=timezone.now(),
        )
        self.ungraded_submission = AssignmentSubmission.objects.create(
            school=self.school,
            assignment=Assignment.objects.create(
                school=self.school, class_subject=self.class_subject,
                title="Unmarked task", maximum_score="10",
                status=Assignment.Status.PUBLISHED, created_by=self.teacher,
            ),
            student=self.student, response_text="Still awaiting review.",
        )
        self.guardian = Guardian.objects.create(
            school=self.school, full_name="Parent Example", email="parent@example.test",
            user=self.guardian_user,
        )
        self.link = StudentGuardian.objects.create(
            school=self.school, student=self.student, guardian=self.guardian,
            receives_academic_updates=True,
        )
        self.headers = {"HTTP_X_SCHOOL_ID": str(self.school.pk)}

    def test_student_can_feature_only_their_own_graded_submission(self):
        self.client.force_authenticate(user=self.student_user)
        response = self.client.post(
            "/api/student-portfolio/",
            {"kind": "entry", "submission_id": str(self.submission.pk), "caption": "My strongest science work."},
            format="json", **self.headers,
        )
        self.assertEqual(response.status_code, 201)
        self.assertTrue(AuditEvent.objects.filter(
            school=self.school, action="portfolio_work_featured",
            object_id=response.data["id"],
        ).exists())

        portfolio = self.client.get("/api/student-portfolio/", **self.headers)
        self.assertEqual(portfolio.status_code, 200)
        self.assertEqual(portfolio.data["entries"][0]["assignment"], "Science investigation")
        self.assertEqual(portfolio.data["entries"][0]["score"], "18.00")
        self.assertEqual(portfolio.data["entries"][0]["teacher_feedback"], "Clear reasoning and good use of evidence.")

        duplicate = self.client.post(
            "/api/student-portfolio/",
            {"kind": "entry", "submission_id": str(self.submission.pk)},
            format="json", **self.headers,
        )
        self.assertEqual(duplicate.status_code, 409)

    def test_ungraded_or_another_students_work_cannot_be_featured(self):
        self.client.force_authenticate(user=self.student_user)
        ungraded = self.client.post(
            "/api/student-portfolio/",
            {"kind": "entry", "submission_id": str(self.ungraded_submission.pk)},
            format="json", **self.headers,
        )
        self.assertEqual(ungraded.status_code, 400)

        other_submission = AssignmentSubmission.objects.create(
            school=self.school, assignment=self.assignment, student=self.other_student,
            response_text="Another learner's work.", status=AssignmentSubmission.Status.GRADED,
            score="10", graded_by=self.teacher, graded_at=timezone.now(),
        )
        response = self.client.post(
            "/api/student-portfolio/",
            {"kind": "entry", "submission_id": str(other_submission.pk)},
            format="json", **self.headers,
        )
        self.assertEqual(response.status_code, 400)

    def test_student_reflections_and_goals_are_persistent_and_editable(self):
        self.client.force_authenticate(user=self.student_user)
        reflection = self.client.post(
            "/api/student-portfolio/",
            {"kind": "reflection", "title": "What I learned", "body": "I learned to explain my evidence clearly."},
            format="json", **self.headers,
        )
        self.assertEqual(reflection.status_code, 201)
        reflection_id = reflection.data["id"]

        edited = self.client.patch(
            f"/api/student-portfolio/reflections/{reflection_id}/",
            {"title": "What I learned this week"},
            format="json", **self.headers,
        )
        self.assertEqual(edited.status_code, 200)

        goal = self.client.post(
            "/api/student-portfolio/",
            {"kind": "goal", "title": "Improve explanations", "description": "Use evidence in every answer.", "target_date": "2027-02-01"},
            format="json", **self.headers,
        )
        self.assertEqual(goal.status_code, 201)
        goal_id = goal.data["id"]
        completed = self.client.patch(
            f"/api/student-portfolio/goals/{goal_id}/",
            {"status": "completed"},
            format="json", **self.headers,
        )
        self.assertEqual(completed.status_code, 200)

        portfolio = self.client.get("/api/student-portfolio/", **self.headers)
        self.assertEqual(portfolio.data["reflections"][0]["title"], "What I learned this week")
        self.assertEqual(portfolio.data["goals"][0]["status"], "completed")
        self.assertTrue(portfolio.data["goals"][0]["completed_at"])

        removed = self.client.delete(
            f"/api/student-portfolio/reflections/{reflection_id}/", **self.headers
        )
        self.assertEqual(removed.status_code, 204)

    def test_assigned_teacher_can_read_but_not_change_student_portfolio(self):
        self.client.force_authenticate(user=self.student_user)
        created = self.client.post(
            "/api/student-portfolio/",
            {"kind": "reflection", "title": "Progress", "body": "I improved my research."},
            format="json", **self.headers,
        )
        self.client.force_authenticate(user=self.teacher)
        allowed = self.client.get(
            f"/api/student-portfolio/?student_id={self.student.pk}", **self.headers
        )
        self.assertEqual(allowed.status_code, 200)
        self.assertEqual(allowed.data["reflections"], [])
        self.assertEqual(allowed.data["goals"], [])
        denied = self.client.post(
            "/api/student-portfolio/",
            {"kind": "reflection", "title": "Teacher edit", "body": "Not allowed."},
            format="json", **self.headers,
        )
        self.assertEqual(denied.status_code, 403)

        outsider = User.objects.create_user(username="unassigned-teacher", password="test-password-123")
        SchoolMembership.objects.create(
            user=outsider, school=self.school, role=SchoolMembership.Role.TEACHER
        )
        self.client.force_authenticate(user=outsider)
        blocked = self.client.get(
            f"/api/student-portfolio/?student_id={self.student.pk}", **self.headers
        )
        self.assertEqual(blocked.status_code, 403)

    def test_guardian_access_requires_link_and_academic_updates_consent(self):
        self.client.force_authenticate(user=self.guardian_user)
        allowed = self.client.get(
            f"/api/student-portfolio/?student_id={self.student.pk}", **self.headers
        )
        self.assertEqual(allowed.status_code, 200)
        self.assertEqual(allowed.data["reflections"], [])
        self.assertEqual(allowed.data["goals"], [])

        self.link.receives_academic_updates = False
        self.link.save(update_fields=["receives_academic_updates", "updated_at"])
        blocked = self.client.get(
            f"/api/student-portfolio/?student_id={self.student.pk}", **self.headers
        )
        self.assertEqual(blocked.status_code, 403)

    def test_student_cannot_read_another_students_portfolio(self):
        self.client.force_authenticate(user=self.student_user)
        response = self.client.get(
            f"/api/student-portfolio/?student_id={self.other_student.pk}", **self.headers
        )
        self.assertEqual(response.status_code, 403)
