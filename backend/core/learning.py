from decimal import Decimal, InvalidOperation
from uuid import UUID

from django.contrib.auth import get_user_model
from django.utils.dateparse import parse_datetime

from django.db import transaction, models
from django.db.models import Count
from django.utils import timezone
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import (
    AcademicPeriod, Assignment, AssignmentCriterionScore, AssignmentRubricCriterion, AssignmentSubmission, AttendanceRecord,
    AuditEvent, ClassEnrollment, ClassSubject, FamilyMessage, Guardian,
    ReportCard, SchoolMembership, Student, StudentGuardian,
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
    data["rubric"] = [{
        "id": str(row.pk), "title": row.title, "description": row.description,
        "maximum_points": str(row.maximum_points), "position": row.position,
    } for row in item.rubric_criteria.all()]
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


def _submission_payload(row, assignment):
    return {
        "id": str(row.pk), "student_id": str(row.student_id),
        "student_name": f"{row.student.first_name} {row.student.last_name}",
        "admission_number": row.student.admission_number,
        "response_text": row.response_text, "submitted_at": row.submitted_at.isoformat(),
        "status": row.status, "score": str(row.score) if row.score is not None else None,
        "feedback": row.feedback,
        "is_late": bool(assignment.due_at and row.submitted_at > assignment.due_at),
        "rubric_scores": [{
            "criterion_id": str(mark.criterion_id), "criterion_title": mark.criterion.title,
            "score": str(mark.score), "maximum_points": str(mark.criterion.maximum_points),
            "feedback": mark.feedback,
        } for mark in row.criterion_scores.select_related("criterion").all()],
    }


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
        counts = {row["status"]: row["total"] for row in attendance.values("status").annotate(total=Count("id"))}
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
                    "is_late": bool(item.due_at and submissions[str(item.pk)].submitted_at > item.due_at),
                    "rubric_scores": [{
                        "criterion_id": str(mark.criterion_id), "criterion_title": mark.criterion.title,
                        "score": str(mark.score), "maximum_points": str(mark.criterion.maximum_points),
                        "feedback": mark.feedback,
                    } for mark in submissions[str(item.pk)].criterion_scores.select_related("criterion").all()],
                } if str(item.pk) in submissions else None),
            } for item in assignment_rows],
        })


class FamilyMessageAPIView(APIView):
    """Private, school-scoped messaging only between a linked guardian and assigned teacher."""
    permission_classes = [IsAuthenticated]

    def _contacts(self, request, membership, school_id):
        contacts = []
        if membership.role == SchoolMembership.Role.GUARDIAN:
            links = StudentGuardian.objects.filter(
                school_id=school_id, guardian__school_id=school_id,
                guardian__user=request.user, receives_academic_updates=True,
                student__status=Student.Status.ACTIVE,
            ).select_related("student", "guardian")
            for link in links:
                enrollments = ClassEnrollment.objects.filter(
                    school_id=school_id, student=link.student, is_active=True
                ).values_list("school_class_id", flat=True)
                assignments = ClassSubject.objects.filter(
                    school_id=school_id, school_class_id__in=enrollments,
                    teacher__isnull=False,
                ).select_related("teacher", "subject")
                teachers = {}
                for row in assignments:
                    teachers[str(row.teacher_id)] = {
                        "id": str(row.teacher_id),
                        "name": row.teacher.get_full_name() or row.teacher.get_username(),
                        "role": "teacher",
                        "subject": row.subject.name,
                    }
                contacts.append({
                    "student_id": str(link.student_id),
                    "student_name": f"{link.student.first_name} {link.student.last_name}",
                    "counterparts": list(teachers.values()),
                })
        elif membership.role == SchoolMembership.Role.TEACHER:
            assigned = ClassSubject.objects.filter(
                school_id=school_id, teacher=request.user
            ).values_list("school_class_id", flat=True)
            enrollments = ClassEnrollment.objects.filter(
                school_id=school_id, school_class_id__in=assigned,
                is_active=True, student__status=Student.Status.ACTIVE,
            ).select_related("student").distinct()
            for enrollment in enrollments:
                guardians = StudentGuardian.objects.filter(
                    school_id=school_id, student=enrollment.student,
                    receives_academic_updates=True, guardian__user__isnull=False,
                ).select_related("guardian__user")
                recipients = {}
                for link in guardians:
                    user = link.guardian.user
                    recipients[str(user.pk)] = {
                        "id": str(user.pk),
                        "name": user.get_full_name() or user.get_username(),
                        "role": "guardian",
                    }
                contacts.append({
                    "student_id": str(enrollment.student_id),
                    "student_name": f"{enrollment.student.first_name} {enrollment.student.last_name}",
                    "counterparts": list(recipients.values()),
                })
        return contacts

    def get(self, request):
        membership, school_id = _school_role(request)
        if membership is None or membership.role not in {SchoolMembership.Role.TEACHER, SchoolMembership.Role.GUARDIAN}:
            return Response({"detail": "Private family messaging is available to linked guardians and assigned teachers."}, status=403)
        contacts = self._contacts(request, membership, school_id)
        allowed_student_ids = [row["student_id"] for row in contacts]
        student_id = request.query_params.get("student_id")
        if student_id and student_id not in allowed_student_ids:
            return Response({"detail": "You do not have a messaging relationship for this student."}, status=403)
        rows = FamilyMessage.objects.filter(
            school_id=school_id,
            student_id__in=allowed_student_ids,
        ).filter(models.Q(sender=request.user) | models.Q(recipient=request.user)).select_related("sender", "recipient", "student")
        if student_id:
            rows = rows.filter(student_id=student_id)
        FamilyMessage.objects.filter(
            pk__in=rows.filter(recipient=request.user, read_at__isnull=True).values("pk")
        ).update(read_at=timezone.now())
        messages = [{
            "id": str(row.pk),
            "student_id": str(row.student_id),
            "sender_id": str(row.sender_id),
            "sender_name": row.sender.get_full_name() or row.sender.get_username(),
            "recipient_id": str(row.recipient_id),
            "recipient_name": row.recipient.get_full_name() or row.recipient.get_username(),
            "message": row.message,
            "created_at": row.created_at.isoformat(),
            "read": row.read_at is not None or row.recipient_id == request.user.id,
        } for row in rows.order_by("created_at")]
        return Response({"contacts": contacts, "messages": messages})

    @transaction.atomic
    def post(self, request):
        membership, school_id = _school_role(request)
        if membership is None or membership.role not in {SchoolMembership.Role.TEACHER, SchoolMembership.Role.GUARDIAN}:
            return Response({"detail": "Only linked guardians and assigned teachers can send private family messages."}, status=403)
        student_id = request.data.get("student_id")
        recipient_id = request.data.get("recipient_id")
        message = str(request.data.get("message", "")).strip()
        if not message or len(message) > 5000:
            return Response({"message": "Enter a message of 1–5,000 characters."}, status=400)
        try:
            UUID(str(student_id))
        except (ValueError, TypeError, AttributeError):
            return Response({"student_id": "Choose a valid student record."}, status=400)
        User = get_user_model()
        recipient = User.objects.filter(pk=recipient_id, is_active=True).first()
        if recipient is None:
            return Response({"recipient_id": "Choose a valid active school contact."}, status=400)
        student = Student.objects.filter(pk=student_id, school_id=school_id, status=Student.Status.ACTIVE).first()
        if student is None:
            return Response({"detail": "Student record not found."}, status=404)
        enrolled_class_ids = ClassEnrollment.objects.filter(
            school_id=school_id, student=student, is_active=True
        ).values_list("school_class_id", flat=True)
        assigned = ClassSubject.objects.filter(
            school_id=school_id, school_class_id__in=enrolled_class_ids,
            teacher_id=recipient_id if membership.role == SchoolMembership.Role.GUARDIAN else request.user.id,
        ).exists()
        if membership.role == SchoolMembership.Role.GUARDIAN:
            linked = StudentGuardian.objects.filter(
                school_id=school_id, student=student, guardian__user=request.user,
                receives_academic_updates=True,
            ).exists()
            recipient_membership = SchoolMembership.objects.filter(
                user_id=recipient_id, school_id=school_id, role=SchoolMembership.Role.TEACHER,
                is_active=True, school__is_active=True,
            ).exists()
            allowed = linked and recipient_membership and assigned
        else:
            linked = StudentGuardian.objects.filter(
                school_id=school_id, student=student, guardian__user_id=recipient_id,
                receives_academic_updates=True,
            ).exists()
            recipient_membership = SchoolMembership.objects.filter(
                user_id=recipient_id, school_id=school_id, role=SchoolMembership.Role.GUARDIAN,
                is_active=True, school__is_active=True,
            ).exists()
            allowed = assigned and linked and recipient_membership
        if not allowed:
            return Response({"detail": "Messages are allowed only between this student's linked guardian and an assigned class teacher."}, status=403)
        item = FamilyMessage.objects.create(
            school_id=school_id, student=student, sender=request.user,
            recipient=recipient, message=message,
        )
        AuditEvent.objects.create(
            school_id=school_id, actor=request.user, action="family_message_sent",
            object_type="FamilyMessage", object_id=str(item.pk),
            details={"student_id": str(student.pk), "recipient_id": str(recipient.pk)},
        )
        return Response({"id": str(item.pk), "created_at": item.created_at.isoformat()}, status=201)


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
            if membership.campus_id:
                rows = rows.filter(class_subject__school_class__campus_id=membership.campus_id)
        elif membership.role not in {SchoolMembership.Role.OWNER, SchoolMembership.Role.ADMIN}:
            return Response({"detail": "This role cannot access assignments."}, status=403)
        return Response([_assignment_payload(item) for item in rows.order_by("due_at", "-created_at")])

    @transaction.atomic
    def post(self, request):
        membership, school_id = _school_role(request)
        if membership is None or membership.role not in {SchoolMembership.Role.OWNER, SchoolMembership.Role.ADMIN, SchoolMembership.Role.TEACHER}:
            return Response({"detail": "Only school leaders and assigned teachers can create assignments."}, status=403)
        class_subject_id = request.data.get("class_subject")
        try:
            UUID(str(class_subject_id))
        except (ValueError, TypeError, AttributeError):
            return Response({"class_subject": "Choose a valid class subject."}, status=400)
        class_subject = ClassSubject.objects.filter(pk=class_subject_id, school_id=school_id).select_related("school_class", "subject").first()
        if class_subject is None:
            return Response({"class_subject": "Choose a class subject belonging to this school."}, status=400)
        if membership.role == SchoolMembership.Role.TEACHER and (
            class_subject.teacher_id != request.user.id
            or (membership.campus_id and class_subject.school_class.campus_id != membership.campus_id)
        ):
            return Response({"detail": "Teachers may create assignments only for their own subjects at their assigned campus."}, status=403)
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
        due_raw = request.data.get("due_at") or None
        due_at = parse_datetime(str(due_raw)) if due_raw else None
        if due_raw and due_at is None:
            return Response({"due_at": "Enter a valid ISO 8601 date and time."}, status=400)
        if due_at is not None and timezone.is_naive(due_at):
            due_at = timezone.make_aware(due_at, timezone.get_current_timezone())
        raw_rubric = request.data.get("rubric", [])
        if not isinstance(raw_rubric, list) or len(raw_rubric) > 12:
            return Response({"rubric": "Provide up to 12 rubric criteria."}, status=400)
        rubric_rows = []
        rubric_total = Decimal("0")
        for position, criterion in enumerate(raw_rubric):
            if not isinstance(criterion, dict):
                return Response({"rubric": "Each rubric criterion must be an object."}, status=400)
            criterion_title = str(criterion.get("title", "")).strip()
            description = str(criterion.get("description", "")).strip()
            if not criterion_title or len(criterion_title) > 120 or len(description) > 500:
                return Response({"rubric": "Each criterion needs a title up to 120 characters and description up to 500 characters."}, status=400)
            try:
                points = Decimal(str(criterion.get("maximum_points")))
                if points <= 0 or points.as_tuple().exponent < -2:
                    raise InvalidOperation
            except (InvalidOperation, ValueError, TypeError):
                return Response({"rubric": f"Enter positive points (up to 2 decimal places) for {criterion_title}."}, status=400)
            rubric_total += points
            rubric_rows.append((criterion_title, description, points, position))
        if rubric_rows and rubric_total != maximum_score:
            return Response({"rubric": f"Rubric points must add up exactly to the assignment maximum score ({maximum_score})."}, status=400)
        status_value = request.data.get("status", Assignment.Status.DRAFT)
        if status_value not in {Assignment.Status.DRAFT, Assignment.Status.PUBLISHED}:
            return Response({"status": "New assignments must be draft or published."}, status=400)
        item = Assignment.objects.create(
            school_id=school_id, class_subject=class_subject, title=title,
            instructions=instructions, maximum_score=maximum_score, due_at=due_at,
            status=status_value, created_by=request.user,
            published_at=timezone.now() if status_value == Assignment.Status.PUBLISHED else None,
        )
        for criterion_title, description, points, position in rubric_rows:
            AssignmentRubricCriterion.objects.create(
                school_id=school_id, assignment=item, title=criterion_title,
                description=description, maximum_points=points, position=position,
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
        if membership.role == SchoolMembership.Role.TEACHER and (
            item.class_subject.teacher_id != request.user.id
            or (membership.campus_id and item.class_subject.school_class.campus_id != membership.campus_id)
        ):
            return Response({"detail": "Teachers may edit only their own subjects at their assigned campus."}, status=403)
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
            student = Student.objects.filter(school_id=school_id, user=request.user, status=Student.Status.ACTIVE).first()
            if student is None:
                return Response({"detail": "Your student account is not linked."}, status=403)
            rows = AssignmentSubmission.objects.filter(school_id=school_id, assignment=item, student=student)
        elif membership.role in {SchoolMembership.Role.OWNER, SchoolMembership.Role.ADMIN}:
            rows = item.submissions.select_related("student")
        elif membership.role == SchoolMembership.Role.TEACHER and item.class_subject.teacher_id == request.user.id and (
            membership.campus_id is None or item.class_subject.school_class.campus_id == membership.campus_id
        ):
            rows = item.submissions.select_related("student")
        else:
            return Response({"detail": "You cannot view submissions for this assignment."}, status=403)
        return Response([_submission_payload(row, item) for row in rows.order_by("-submitted_at")])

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
        if membership.role == SchoolMembership.Role.TEACHER and (
            item.class_subject.teacher_id != request.user.id
            or (membership.campus_id and item.class_subject.school_class.campus_id != membership.campus_id)
        ):
            return Response({"detail": "Teachers may grade only their own subjects at their assigned campus."}, status=403)
        submission = AssignmentSubmission.objects.select_for_update().filter(pk=submission_id, assignment=item, school_id=school_id).first()
        if submission is None:
            return Response({"detail": "Submission not found."}, status=404)
        criteria = list(item.rubric_criteria.all())
        criterion_marks = []
        if criteria:
            raw_marks = request.data.get("rubric_scores")
            if not isinstance(raw_marks, list) or len(raw_marks) != len(criteria):
                return Response({"rubric_scores": "Provide a score for every rubric criterion."}, status=400)
            submitted_by_id = {}
            for mark in raw_marks:
                if not isinstance(mark, dict):
                    return Response({"rubric_scores": "Each rubric score must be an object."}, status=400)
                criterion_id = str(mark.get("criterion_id", ""))
                if criterion_id in submitted_by_id:
                    return Response({"rubric_scores": "A rubric criterion may be scored only once."}, status=400)
                submitted_by_id[criterion_id] = mark
            if set(submitted_by_id) != {str(row.pk) for row in criteria}:
                return Response({"rubric_scores": "Scores must match the criteria defined for this assignment."}, status=400)
            score = Decimal("0")
            for criterion in criteria:
                mark = submitted_by_id[str(criterion.pk)]
                try:
                    points = Decimal(str(mark.get("score")))
                    if points < 0 or points > criterion.maximum_points or points.as_tuple().exponent < -2:
                        raise InvalidOperation
                except (InvalidOperation, ValueError, TypeError):
                    return Response({"rubric_scores": f"Enter a score between 0 and {criterion.maximum_points} for {criterion.title}."}, status=400)
                criterion_feedback = str(mark.get("feedback", "")).strip()
                if len(criterion_feedback) > 500:
                    return Response({"rubric_scores": "Criterion feedback must be 500 characters or fewer."}, status=400)
                score += points
                criterion_marks.append((criterion, points, criterion_feedback))
        else:
            try:
                score = Decimal(str(request.data.get("score")))
                if score < 0 or score > item.maximum_score or score.as_tuple().exponent < -2:
                    raise InvalidOperation
            except (InvalidOperation, ValueError, TypeError):
                return Response({"score": f"Enter a score between 0 and {item.maximum_score}."}, status=400)
        feedback = str(request.data.get("feedback", "")).strip()
        if len(feedback) > 5000:
            return Response({"feedback": "Feedback must be 5,000 characters or fewer."}, status=400)
        if criterion_marks:
            AssignmentCriterionScore.objects.filter(submission=submission).delete()
            for criterion, points, criterion_feedback in criterion_marks:
                AssignmentCriterionScore.objects.create(
                    school_id=school_id, submission=submission, criterion=criterion,
                    score=points, feedback=criterion_feedback,
                )
        submission.score = score
        submission.feedback = feedback
        submission.status = AssignmentSubmission.Status.GRADED
        submission.graded_by = request.user
        submission.graded_at = timezone.now()
        submission.save()
        AuditEvent.objects.create(school_id=school_id, actor=request.user, action="assignment_graded", object_type="AssignmentSubmission", object_id=str(submission.pk), details={"score": str(score), "assignment_id": str(item.pk), "rubric_criteria": len(criterion_marks)})
        return Response(_submission_payload(submission, item))
