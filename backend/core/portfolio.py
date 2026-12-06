from uuid import UUID

from django.db import IntegrityError, transaction
from django.utils import timezone
from django.utils.dateparse import parse_date
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import (
    AssignmentSubmission,
    AuditEvent,
    ClassEnrollment,
    ClassSubject,
    ReportCard,
    SchoolMembership,
    Student,
    StudentGuardian,
    StudentLearningGoal,
    StudentLearningReflection,
    StudentPortfolioEntry,
)


def _membership(request):
    school_id = request.headers.get("X-School-ID")
    if not school_id:
        return None, None
    membership = SchoolMembership.objects.filter(
        user=request.user,
        school_id=school_id,
        is_active=True,
        school__is_active=True,
    ).first()
    return membership, school_id


def _student_for_read(request, membership, school_id, student_id):
    if membership.role == SchoolMembership.Role.STUDENT:
        student = Student.objects.filter(
            school_id=school_id,
            user=request.user,
            status=Student.Status.ACTIVE,
        ).first()
        if student is None or (student_id and str(student.pk) != str(student_id)):
            return None, Response({"detail": "You can access only your own active student portfolio."}, status=403)
        return student, None

    if not student_id:
        return None, Response({"student_id": "Select a student record to view its portfolio."}, status=400)
    try:
        UUID(str(student_id))
    except (ValueError, TypeError, AttributeError):
        return None, Response({"student_id": "Choose a valid student record."}, status=400)

    student = Student.objects.filter(
        pk=student_id, school_id=school_id, status=Student.Status.ACTIVE
    ).first()
    if student is None:
        return None, Response({"detail": "Student record not found."}, status=404)

    if membership.role in {SchoolMembership.Role.OWNER, SchoolMembership.Role.ADMIN}:
        return student, None

    if membership.role == SchoolMembership.Role.TEACHER:
        enrolled_class_ids = ClassEnrollment.objects.filter(
            school_id=school_id, student=student, is_active=True
        ).values_list("school_class_id", flat=True)
        allowed = ClassSubject.objects.filter(
            school_id=school_id,
            school_class_id__in=enrolled_class_ids,
            teacher=request.user,
        ).exists()
        if allowed:
            return student, None

    if membership.role == SchoolMembership.Role.GUARDIAN:
        linked = StudentGuardian.objects.filter(
            school_id=school_id,
            student=student,
            guardian__user=request.user,
            receives_academic_updates=True,
        ).exists()
        if linked:
            return student, None

    return None, Response({"detail": "You do not have permission to view this student's portfolio."}, status=403)


def _portfolio_payload(student, school_id, *, include_private_notes=False):
    entries = []
    for row in StudentPortfolioEntry.objects.filter(
        school_id=school_id, student=student,
        submission__school_id=school_id,
        submission__assignment__school_id=school_id,
        submission__assignment__class_subject__school_id=school_id,
    ).select_related(
        "submission__assignment__class_subject__subject",
        "submission__assignment__class_subject__school_class",
    ).prefetch_related("submission__criterion_scores__criterion"):
        submission = row.submission
        assignment = submission.assignment
        entries.append({
            "id": str(row.pk),
            "submission_id": str(submission.pk),
            "caption": row.caption,
            "created_at": row.created_at.isoformat(),
            "assignment": assignment.title,
            "subject": assignment.class_subject.subject.name,
            "class_name": assignment.class_subject.school_class.name,
            "submitted_at": submission.submitted_at.isoformat(),
            "response_text": submission.response_text,
            "score": str(submission.score) if submission.score is not None else None,
            "maximum_score": str(assignment.maximum_score),
            "teacher_feedback": submission.feedback,
            "rubric_scores": [{
                "criterion": mark.criterion.title,
                "score": str(mark.score),
                "maximum_points": str(mark.criterion.maximum_points),
                "feedback": mark.feedback,
            } for mark in submission.criterion_scores.all()],
        })

    reflections = [{
        "id": str(row.pk), "title": row.title, "body": row.body,
        "created_at": row.created_at.isoformat(),
    } for row in StudentLearningReflection.objects.filter(
        school_id=school_id, student=student
    )] if include_private_notes else []

    goals = [{
        "id": str(row.pk), "title": row.title, "description": row.description,
        "target_date": row.target_date.isoformat() if row.target_date else None,
        "status": row.status, "completed_at": row.completed_at.isoformat() if row.completed_at else None,
        "created_at": row.created_at.isoformat(),
    } for row in StudentLearningGoal.objects.filter(
        school_id=school_id, student=student
    )] if include_private_notes else []

    reports = [{
        "id": str(row.pk),
        "period": row.academic_period.name,
        "class_name": row.school_class.name,
        "overall_percentage": str(row.overall_percentage) if row.overall_percentage is not None else None,
        "overall_grade": row.overall_grade,
        "published_at": row.published_at.isoformat() if row.published_at else None,
    } for row in ReportCard.objects.filter(
        school_id=school_id, student=student, status=ReportCard.Status.PUBLISHED
    ).select_related("academic_period", "school_class").order_by("-published_at")]

    timeline = (
        [{"kind": "work", "title": item["assignment"], "date": item["created_at"], "detail": item["subject"]} for item in entries]
        + [{"kind": "reflection", "title": item["title"], "date": item["created_at"], "detail": "Student reflection"} for item in reflections]
        + [{"kind": "goal", "title": item["title"], "date": item["created_at"], "detail": item["status"].replace("_", " ").title()} for item in goals]
        + [{"kind": "report_card", "title": item["period"], "date": item["published_at"], "detail": item["overall_grade"] or "Published report card"} for item in reports]
    )
    timeline.sort(key=lambda item: item["date"] or "", reverse=True)

    return {
        "student": {
            "id": str(student.pk),
            "name": f"{student.first_name} {student.last_name}",
            "grade": student.grade,
            "section": student.section,
        },
        "entries": entries,
        "reflections": reflections,
        "goals": goals,
        "published_report_cards": reports,
        "timeline": timeline,
    }


class StudentPortfolioAPIView(APIView):
    """Private student-curated work, reflections and goals with relationship-based reads."""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        membership, school_id = _membership(request)
        if membership is None:
            return Response({"detail": "An active school membership is required."}, status=403)
        student, error = _student_for_read(
            request, membership, school_id, request.query_params.get("student_id")
        )
        if error:
            return error
        return Response(_portfolio_payload(
            student, school_id,
            include_private_notes=membership.role == SchoolMembership.Role.STUDENT,
        ))

    @transaction.atomic
    def post(self, request):
        membership, school_id = _membership(request)
        if membership is None or membership.role != SchoolMembership.Role.STUDENT:
            return Response({"detail": "Only the linked student can curate their portfolio."}, status=403)
        student = Student.objects.filter(
            school_id=school_id, user=request.user, status=Student.Status.ACTIVE
        ).first()
        if student is None:
            return Response({"detail": "Your student account is not linked to an active school record."}, status=403)

        kind = str(request.data.get("kind", "")).strip()
        if kind == "entry":
            try:
                UUID(str(request.data.get("submission_id", "")))
            except (ValueError, TypeError, AttributeError):
                return Response({"submission_id": "Choose a valid completed submission."}, status=400)
            submission = AssignmentSubmission.objects.filter(
                pk=request.data.get("submission_id"),
                school_id=school_id,
                student=student,
                assignment__school_id=school_id,
                assignment__class_subject__school_id=school_id,
                status=AssignmentSubmission.Status.GRADED,
            ).select_related("assignment").first()
            if submission is None:
                return Response({"detail": "Only your own graded written work can be added to the portfolio."}, status=400)
            enrolled = ClassEnrollment.objects.filter(
                school_id=school_id, student=student,
                school_class_id=submission.assignment.class_subject.school_class_id,
                is_active=True,
            ).exists()
            if not enrolled:
                return Response({"detail": "The assignment must belong to one of your active class enrolments."}, status=400)
            caption = str(request.data.get("caption", "")).strip()
            if len(caption) > 500:
                return Response({"caption": "Keep the caption under 500 characters."}, status=400)
            try:
                with transaction.atomic():
                    item = StudentPortfolioEntry.objects.create(
                        school_id=school_id, student=student, submission=submission, caption=caption
                    )
            except IntegrityError:
                return Response({"detail": "This assignment is already featured in your portfolio."}, status=409)
            action, object_type, object_id = "portfolio_work_featured", "StudentPortfolioEntry", item.pk
            result = {"id": str(item.pk), "kind": "entry"}

        elif kind == "reflection":
            title = str(request.data.get("title", "")).strip()
            body = str(request.data.get("body", "")).strip()
            if not title or len(title) > 120:
                return Response({"title": "Enter a title of 1–120 characters."}, status=400)
            if not body or len(body) > 3000:
                return Response({"body": "Enter a reflection of 1–3,000 characters."}, status=400)
            item = StudentLearningReflection.objects.create(
                school_id=school_id, student=student, title=title, body=body
            )
            action, object_type, object_id = "learning_reflection_created", "StudentLearningReflection", item.pk
            result = {"id": str(item.pk), "kind": "reflection"}

        elif kind == "goal":
            title = str(request.data.get("title", "")).strip()
            description = str(request.data.get("description", "")).strip()
            target_raw = request.data.get("target_date") or None
            target_date = parse_date(str(target_raw)) if target_raw else None
            if not title or len(title) > 120:
                return Response({"title": "Enter a goal title of 1–120 characters."}, status=400)
            if len(description) > 1000:
                return Response({"description": "Keep the description under 1,000 characters."}, status=400)
            if target_raw and target_date is None:
                return Response({"target_date": "Enter a valid YYYY-MM-DD date."}, status=400)
            item = StudentLearningGoal.objects.create(
                school_id=school_id, student=student, title=title,
                description=description, target_date=target_date,
            )
            action, object_type, object_id = "learning_goal_created", "StudentLearningGoal", item.pk
            result = {"id": str(item.pk), "kind": "goal"}
        else:
            return Response({"kind": "Choose entry, reflection or goal."}, status=400)

        AuditEvent.objects.create(
            school_id=school_id, actor=request.user, action=action,
            object_type=object_type, object_id=str(object_id), details={"student_id": str(student.pk)},
        )
        return Response(result, status=201)

    @transaction.atomic
    def patch(self, request, kind, record_id):
        membership, school_id = _membership(request)
        if membership is None or membership.role != SchoolMembership.Role.STUDENT:
            return Response({"detail": "Only the linked student can edit their portfolio."}, status=403)
        student = Student.objects.filter(
            school_id=school_id, user=request.user, status=Student.Status.ACTIVE
        ).first()
        if student is None:
            return Response({"detail": "Your student account is not linked."}, status=403)

        if kind == "entries":
            item = StudentPortfolioEntry.objects.filter(pk=record_id, school_id=school_id, student=student).first()
            if item is None:
                return Response({"detail": "Portfolio entry not found."}, status=404)
            caption = str(request.data.get("caption", "")).strip()
            if len(caption) > 500:
                return Response({"caption": "Keep the caption under 500 characters."}, status=400)
            item.caption = caption
            item.save(update_fields=["caption", "updated_at"])
            object_type, action = "StudentPortfolioEntry", "portfolio_caption_updated"
        elif kind == "reflections":
            item = StudentLearningReflection.objects.filter(pk=record_id, school_id=school_id, student=student).first()
            if item is None:
                return Response({"detail": "Reflection not found."}, status=404)
            title = str(request.data.get("title", item.title)).strip()
            body = str(request.data.get("body", item.body)).strip()
            if not title or len(title) > 120 or not body or len(body) > 3000:
                return Response({"detail": "Provide a title (1–120 characters) and reflection (1–3,000 characters)."}, status=400)
            item.title, item.body = title, body
            item.save(update_fields=["title", "body", "updated_at"])
            object_type, action = "StudentLearningReflection", "learning_reflection_updated"
        elif kind == "goals":
            item = StudentLearningGoal.objects.filter(pk=record_id, school_id=school_id, student=student).first()
            if item is None:
                return Response({"detail": "Learning goal not found."}, status=404)
            if "title" in request.data:
                title = str(request.data["title"]).strip()
                if not title or len(title) > 120:
                    return Response({"title": "Enter a goal title of 1–120 characters."}, status=400)
                item.title = title
            if "description" in request.data:
                description = str(request.data["description"]).strip()
                if len(description) > 1000:
                    return Response({"description": "Keep the description under 1,000 characters."}, status=400)
                item.description = description
            if "target_date" in request.data:
                raw = request.data.get("target_date") or None
                parsed = parse_date(str(raw)) if raw else None
                if raw and parsed is None:
                    return Response({"target_date": "Enter a valid YYYY-MM-DD date."}, status=400)
                item.target_date = parsed
            if "status" in request.data:
                requested = request.data["status"]
                if requested not in {StudentLearningGoal.Status.ACTIVE, StudentLearningGoal.Status.COMPLETED}:
                    return Response({"status": "Choose active or completed."}, status=400)
                item.status = requested
                item.completed_at = timezone.now() if requested == StudentLearningGoal.Status.COMPLETED else None
            item.save()
            object_type, action = "StudentLearningGoal", "learning_goal_updated"
        else:
            return Response({"detail": "Choose entries, reflections or goals."}, status=404)

        AuditEvent.objects.create(
            school_id=school_id, actor=request.user, action=action,
            object_type=object_type, object_id=str(item.pk), details={"student_id": str(student.pk)},
        )
        return Response({"id": str(item.pk), "updated": True})

    @transaction.atomic
    def delete(self, request, kind, record_id):
        membership, school_id = _membership(request)
        if membership is None or membership.role != SchoolMembership.Role.STUDENT:
            return Response({"detail": "Only the linked student can remove portfolio content."}, status=403)
        student = Student.objects.filter(
            school_id=school_id, user=request.user, status=Student.Status.ACTIVE
        ).first()
        if student is None:
            return Response({"detail": "Your student account is not linked."}, status=403)

        models_by_kind = {
            "entries": (StudentPortfolioEntry, "StudentPortfolioEntry"),
            "reflections": (StudentLearningReflection, "StudentLearningReflection"),
            "goals": (StudentLearningGoal, "StudentLearningGoal"),
        }
        config = models_by_kind.get(kind)
        if config is None:
            return Response({"detail": "Choose entries, reflections or goals."}, status=404)
        model, object_type = config
        item = model.objects.filter(pk=record_id, school_id=school_id, student=student).first()
        if item is None:
            return Response({"detail": "Portfolio item not found."}, status=404)
        object_id = str(item.pk)
        item.delete()
        AuditEvent.objects.create(
            school_id=school_id, actor=request.user, action="portfolio_item_removed",
            object_type=object_type, object_id=object_id, details={"student_id": str(student.pk)},
        )
        return Response(status=204)
