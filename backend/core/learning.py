from decimal import Decimal, InvalidOperation

from django.db import transaction
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import (
    AcademicPeriod, Assignment, AssignmentSubmission, AttendanceRecord,
    AuditEvent, ClassEnrollment, ClassSubject, ReportCard, SchoolMembership,
    Student,
)


def _school_role(request):
    school_id = request.headers.get("X-School-ID")
    if not school_id:
        return None, None
    membership = SchoolMembership.objects.filter(
        user=request.user, school_id=school_id, is_active=True, school__is_active=True,
    ).select_related("school").first()
    return membership, school_id


def _assignment_payload(item, *, include_submissions=False):
    data = {
        "id": str(item.pk),
        "title": item.title,
        "instructions": item.instructions,
        "due_at": item.due_at.isoformat() if item.due_at else None,
        "maximum_score": str(item.maximum_score),
        "status": item.status,
        "published_at": item.published_at.isoformat() if item.published_at else None,
        "class_subject": str(item.class_subject_id),
        "class_name": item.class_subject.school_class.name,
        "subject": item.class_subject.subject.name,
        "teacher_id": item.class_subject.teacher_id,
        "created_at": item.created_at.isoformat(),
    }
    if include_submissions:
        data["submissions"] = [
            {
                "id": str(row.pk),
                "student_id": str(row.student_id),
                "student_name": f"{row.student.first_name} {row.student.last_name}",
                "admission_number": row.student.admission_number,
                "response_text": row.response_text,
                "submitted_at": row.submitted_at.isoformat(),
                "status": row.status,
                "score": str(row.score) if row.score is not None else None,
                "feedback": row.feedback,
            }
            for row in item.submissions.select_related("student").all()
        ]
    return data


def _assignment_queryset(school_id):
    return Assignment.objects.filter(school_id=school_id).select_related(
        "class_subject__school_class", "class_subject__subject", "class_subject__teacher", "created_by"
    )


class StudentPortalAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        membership, school_id = _school_role(request)
        if membership is None or membership.role != SchoolMembership.Role.STUDENT:
            return Response({"detail": "A student membership is required for this learning space."}, status=403)
        student = Student.objects.filter(
            school_id=school_id, user=request.user, status=Student.Status.ACTIVE
        ).first()
        if student is None:
            return Response({"detail": "Your student account is not linked to an active school record."}, status=403)

        enrollments = ClassEnrollment.objects.filter(
            school_id=school_id, student=student, is_active=True
        ).select_related("school_class")
        class_ids = list(enrollments.values_list("school_class_id", flat=True))
        attendance = AttendanceRecord.objects.filter(
            school_id=school_id, student=student, school_class__school_id=school_id
        ).order_by("-attendance_date")
        attendance_rows = list(attendance.values("attendance_date", "status")[:30])
        counts = {row["status"]: row["total"] for row in attendance.values("status").annotate(total=__import__("django.db.models", fromlist=["Count"]).Count("id"))}
        total = sum(counts.values())
        present = counts.get("present", 0) + counts.get("late", 0)
        report_cards = ReportCard.objects.filter(
            school_id=school_id, student=student, status=ReportCard.Status.PUBLISHED
        ).select_related("academic_period", "school_class").prefetch_related("subjects").order_by("-published_at")
        assignment_rows = _assignment_queryset(school_id).filter(
            class_subject__school_class_id__in=class_ids,
            status__in=[Assignment.Status.PUBLISHED, Assignment.Status.CLOSED],
        ).order_by("due_at", "-created_at")
        submissions = {
            str(row.assignment_id): row
            for row in AssignmentSubmission.objects.filter(school_id=school_id, student=student, assignment__in=assignment_rows)
        }
        return Response({
            "student": {
                "id": str(student.pk), "name": f"{student.first_name} {student.last_name}",
                "admission_number": student.admission_number, "grade": student.grade,
                "section": student.section,
            },
            "classes": [{"id": str(row.school_class_id), "name": row.school_class.name} for row in enrollments],
            "attendance": {
                "total_sessions": total, "present_or_late": present,
                "attendance_rate": round(present / total * 100, 1) if total else None,
                "recent": [{"date": row["attendance_date"].isoformat(), "status": row["status"]} for row in attendance_rows],
            },
            "report_cards": [{
                "id": str(card.pk), "period": card.academic_period.name,
                "class_name": card.school_class.name, "overall_percentage": str(card.overall_percentage) if card.overall_percentage is not None else None,
                "overall_grade": card.overall_grade, "published_at": card.published_at.isoformat() if card.published_at else None,
                "subjects": [{
                    "subject": subject.subject_name,
                    "percentage": str(subject.percentage) if subject.percentage is not None else None,
                    "grade": subject.grade_label, "teacher_comment": subject.teacher_comment,
                } for subject in card.subjects.all()],
                "teacher_comment": card.teacher_comment, "principal_comment": card.principal_comment,
            } for card in report_cards],
            "assignments": [{
                **_assignment_payload(item),
                "submission": ({
                    "id": str(submissions[str(item.pk)].pk),
                    "response_text": submissions[str(item.pk)].response_text,
                    "submitted_at": submissions[str(item.pk)].submitted_at.isoformat(),
                    "status": submissions[str(item.pk)].status,
                    "score": str(submissions[str(item.pk)].score) if submissions[str(item.pk)].score is not None else None,
                    "feedback": submissions[str(item.pk)].feedback,
                } if str(item.pk) in submissions else None),
            } for item in assignment_rows],
        })


class AssignmentListCreateAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        membership, school_id = _school_role(request)
        if membership is None:
            return Response({"detail": "An active school membership is required."}, status=403)
        rows = _assignment_queryset(school_id)
        if membership.role == SchoolMembership.Role.STUDENT:
            student = Student.objects.filter(school_id=school_id, user=request.user, status=Student.Status.ACTIVE).first()
            if student is None:
                return Response({"detail": "Your student account is not linked to an active school record."}, status=403)
            class_ids = ClassEnrollment.objects.filter(school_id=school_id, student=student, is_active=True).values_list("school_class_id", flat=True)
            rows = rows.filter(class_subject__school_class_id__in=class_ids, status__in=[Assignment.Status.PUBLISHED, Assignment.Status.CLOSED])
        elif membership.role == SchoolMembership.Role.TEACHER:
            rows = rows.filter(class_subject__teacher=request.user)
        elif membership.role not in {SchoolMembership.Role.OWNER, SchoolMembership.Role.ADMIN}:
            return Response({"detail": "This role cannot access assignments."}, status=403)
        return Response([_assignment_payload(item) for item in rows.order_by("due_at", "-created_at")])

    @transaction.atomic
    def post(self, request):
        membership, school_id = _school_role(request)
        if membership is None or membership.role not in {SchoolMembership.Role.OWNER, SchoolMembership.Role.ADMIN, SchoolMembership.Role.TEACHER}:
            return Response({"detail": "Only school leaders and assigned teachers can create assignments."}, status=403)
        class_subject_id = request.data.get("class_subject")
        class_subject = ClassSubject.objects.filter(pk=class_subject_id, school_id=school_id).select_related("school_class", "subject").first()
        if class_subject is None:
            return Response({"class_subject": "Choose a class subject belonging to this school."}, status=400)
        if membership.role == SchoolMembership.Role.TEACHER and class_subject.teacher_id != request.user.id:
            return Response({"detail": "Teachers may create assignments only for their own assigned subjects."}, status=403)
        title = str(request.data.get("title", "")).strip()
        instructions = str(request.data.get("instructions", "")).strip()
        if not title or len(title) > 180:
            return Response({"title": "Enter a title of 1–180 characters."}, status=400)
        try:
            maximum_score = Decimal(str(request.data.get("maximum_score", "100")))
            if maximum_score <= 0:
                raise InvalidOperation
        except (InvalidOperation, ValueError):
            return Response({"maximum_score": "Enter a positive maximum score."}, status=400)
        due_at = request.data.get("due_at") or None
        status_value = request.data.get("status", Assignment.Status.DRAFT)
        if status_value not in {Assignment.Status.DRAFT, Assignment.Status.PUBLISHED}:
            return Response({"status": "New assignments must be draft or published."}, status=400)
        item = Assignment.objects.create(
            school_id=school_id, class_subject=class_subject, title=title,
            instructions=instructions, maximum_score=maximum_score, due_at=due_at,
            status=status_value, created_by=request.user,
            published_at=timezone.now() if status_value == Assignment.Status.PUBLISHED else None,
        )
        AuditEvent.objects.create(
            school_id=school_id, actor=request.user, action="assignment_created",
            object_type="Assignment", object_id=str(item.pk), details={"status": item.status},
        )
        return Response(_assignment_payload(item), status=201)


class AssignmentDetailAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def patch(self, request, assignment_id):
        membership, school_id = _school_role(request)
        if membership is None or membership.role not in {SchoolMembership.Role.OWNER, SchoolMembership.Role.ADMIN, SchoolMembership.Role.TEACHER}:
            return Response({"detail": "You cannot edit this assignment."}, status=403)
        item = _assignment_queryset(school_id).filter(pk=assignment_id).first()
        if item is None:
            return Response({"detail": "Assignment not found."}, status=404)
        if membership.role == SchoolMembership.Role.TEACHER and item.class_subject.teacher_id != request.user.id:
            return Response({"detail": "Teachers may edit only their own assigned subjects."}, status=403)
        if item.submissions.exists():
            return Response({"detail": "An assignment with student submissions cannot be edited. Create a new assignment to preserve the audit trail."}, status=409)
        if "title" in request.data:
            title = str(request.data["title"]).strip()
            if not title or len(title) > 180:
                return Response({"title": "Enter a title of 1–180 characters."}, status=400)
            item.title = title
        if "instructions" in request.data:
            item.instructions = str(request.data["instructions"]).strip()
        if "status" in request.data:
            requested = request.data["status"]
            if requested not in {Assignment.Status.DRAFT, Assignment.Status.PUBLISHED, Assignment.Status.CLOSED}:
                return Response({"status": "Choose draft, published or closed."}, status=400)
            item.status = requested
            if requested == Assignment.Status.PUBLISHED and item.published_at is None:
                item.published_at = timezone.now()
        item.save()
        AuditEvent.objects.create(school_id=school_id, actor=request.user, action="assignment_updated", object_type="Assignment", object_id=str(item.pk), details={"status": item.status})
        return Response(_assignment_payload(item))


class AssignmentSubmissionAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, assignment_id):
        membership, school_id = _school_role(request)
        if membership is None:
            return Response({"detail": "An active school membership is required."}, status=403)
        item = _assignment_queryset(school_id).filter(pk=assignment_id).first()
        if item is None:
            return Response({"detail": "Assignment not found."}, status=404)
        if membership.role == SchoolMembership.Role.STUDENT:
            student = Student.objects.filter(school_id=school_id, user=request.user).first()
            if student is None:
                return Response({"detail": "Your student account is not linked."}, status=403)
            rows = AssignmentSubmission.objects.filter(school_id=school_id, assignment=item, student=student)
        elif membership.role in {SchoolMembership.Role.OWNER, SchoolMembership.Role.ADMIN}:
            rows = item.submissions.select_related("student")
        elif membership.role == SchoolMembership.Role.TEACHER and item.class_subject.teacher_id == request.user.id:
            rows = item.submissions.select_related("student")
        else:
            return Response({"detail": "You cannot view submissions for this assignment."}, status=403)
        return Response([{
            "id": str(row.pk), "student_id": str(row.student_id),
            "student_name": f"{row.student.first_name} {row.student.last_name}",
            "admission_number": row.student.admission_number,
            "response_text": row.response_text, "submitted_at": row.submitted_at.isoformat(),
            "status": row.status, "score": str(row.score) if row.score is not None else None,
            "feedback": row.feedback,
        } for row in rows.order_by("-submitted_at")])

    @transaction.atomic
    def post(self, request, assignment_id):
        membership, school_id = _school_role(request)
        if membership is None or membership.role != SchoolMembership.Role.STUDENT:
            return Response({"detail": "Only the linked student account can submit this work."}, status=403)
        student = Student.objects.filter(school_id=school_id, user=request.user, status=Student.Status.ACTIVE).first()
        if student is None:
            return Response({"detail": "Your student account is not linked to an active student record."}, status=403)
        item = _assignment_queryset(school_id).filter(pk=assignment_id, status=Assignment.Status.PUBLISHED).first()
        if item is None:
            return Response({"detail": "This assignment is not currently open for submissions."}, status=404)
        enrolled = ClassEnrollment.objects.filter(school_id=school_id, student=student, school_class_id=item.class_subject.school_class_id, is_active=True).exists()
        if not enrolled:
            return Response({"detail": "You are not enrolled in the class for this assignment."}, status=403)
        response_text = str(request.data.get("response_text", "")).strip()
        if not response_text or len(response_text) > 20000:
            return Response({"response_text": "Enter your work (up to 20,000 characters)."}, status=400)
        submission = AssignmentSubmission.objects.select_for_update().filter(assignment=item, student=student, school_id=school_id).first()
        if submission and submission.status == AssignmentSubmission.Status.GRADED:
            return Response({"detail": "This submission has already been graded and cannot be changed."}, status=409)
        if submission:
            submission.response_text = response_text
            submission.submitted_at = timezone.now()
            submission.status = AssignmentSubmission.Status.SUBMITTED
            submission.feedback = ""
            submission.score = None
            submission.graded_by = None
            submission.graded_at = None
            submission.save()
        else:
            submission = AssignmentSubmission.objects.create(
                school_id=school_id, assignment=item, student=student,
                response_text=response_text, submitted_at=timezone.now(),
            )
        AuditEvent.objects.create(school_id=school_id, actor=request.user, action="assignment_submitted", object_type="AssignmentSubmission", object_id=str(submission.pk), details={"assignment_id": str(item.pk)})
        return Response({"id": str(submission.pk), "status": submission.status, "submitted_at": submission.submitted_at.isoformat()}, status=201)


class AssignmentGradeAPIView(APIView):
    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def post(self, request, assignment_id, submission_id):
        membership, school_id = _school_role(request)
        if membership is None or membership.role not in {SchoolMembership.Role.OWNER, SchoolMembership.Role.ADMIN, SchoolMembership.Role.TEACHER}:
            return Response({"detail": "Only school leaders or the assigned teacher can review submissions."}, status=403)
        item = _assignment_queryset(school_id).filter(pk=assignment_id).first()
        if item is None:
            return Response({"detail": "Assignment not found."}, status=404)
        if membership.role == SchoolMembership.Role.TEACHER and item.class_subject.teacher_id != request.user.id:
            return Response({"detail": "Teachers may grade only their own assigned subjects."}, status=403)
        submission = AssignmentSubmission.objects.select_for_update().filter(pk=submission_id, assignment=item, school_id=school_id).first()
        if submission is None:
            return Response({"detail": "Submission not found."}, status=404)
        try:
            score = Decimal(str(request.data.get("score")))
            if score < 0 or score > item.maximum_score:
                raise InvalidOperation
        except (InvalidOperation, ValueError):
            return Response({"score": f"Enter a score between 0 and {item.maximum_score}."}, status=400)
        feedback = str(request.data.get("feedback", "")).strip()
        if len(feedback) > 5000:
            return Response({"feedback": "Feedback must be 5,000 characters or fewer."}, status=400)
        submission.score = score
        submission.feedback = feedback
        submission.status = AssignmentSubmission.Status.GRADED
        submission.graded_by = request.user
        submission.graded_at = timezone.now()
        submission.save()
        AuditEvent.objects.create(school_id=school_id, actor=request.user, action="assignment_graded", object_type="AssignmentSubmission", object_id=str(submission.pk), details={"score": str(score), "assignment_id": str(item.pk)})
        return Response({"id": str(submission.pk), "status": submission.status, "score": str(score), "feedback": feedback})
