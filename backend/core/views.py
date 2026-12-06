from uuid import UUID, uuid4

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import DatabaseError, connection, transaction
from django.utils.text import slugify
from django.utils.dateparse import parse_date
from django.utils import timezone
from rest_framework import status, viewsets
from django.db import models
from rest_framework.authtoken.models import Token
from rest_framework.exceptions import MethodNotAllowed, ValidationError as DRFValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from .models import AttendanceRecord, AuditEvent, ClassEnrollment, School, SchoolClass, SchoolMembership, SchoolAnnouncement, Student
from .permissions import HasSchoolMembershipAndRole
from .serializers import StudentSerializer


class HealthAPIView(APIView):
    """Lightweight liveness check used by the hosting platform."""

    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request):
        return Response({"status": "ok", "service": "northstar-api"})


class ReadinessAPIView(APIView):
    """Confirm the API process can also reach its configured database."""

    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request):
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
                cursor.fetchone()
        except DatabaseError:
            return Response(
                {
                    "status": "error",
                    "service": "northstar-api",
                    "database": "unavailable",
                },
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        return Response(
            {
                "status": "ok",
                "service": "northstar-api",
                "database": "ok",
            }
        )


class SchoolSignupAPIView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "signup"

    @transaction.atomic
    def post(self, request):
        User = get_user_model()
        username = str(request.data.get("username", "")).strip()
        email = str(request.data.get("email", "")).strip().lower()
        password = str(request.data.get("password", ""))
        school_name = str(request.data.get("school_name", "")).strip()

        errors = {}
        if not username or len(username) > 150:
            errors["username"] = "Enter a username of 150 characters or fewer."
        elif User.objects.filter(username__iexact=username).exists():
            errors["username"] = "That username is already in use."
        if not email or "@" not in email:
            errors["email"] = "Enter a valid email address."
        elif User.objects.filter(email__iexact=email).exists():
            errors["email"] = "That email address is already registered."
        if not school_name or len(school_name) > 180:
            errors["school_name"] = "Enter a school name of 180 characters or fewer."
        try:
            validate_password(password)
        except ValidationError as exc:
            errors["password"] = list(exc.messages)
        if errors:
            return Response(errors, status=status.HTTP_400_BAD_REQUEST)

        user = User.objects.create_user(username=username, email=email, password=password)
        base_slug = slugify(school_name)[:80] or "school"
        slug = f"{base_slug}-{uuid4().hex[:8]}"
        school = School.objects.create(name=school_name, slug=slug)
        SchoolMembership.objects.create(
            user=user, school=school, role=SchoolMembership.Role.OWNER
        )
        token, _ = Token.objects.get_or_create(user=user)
        return Response(
            {
                "token": token.key,
                "username": user.get_username(),
                "schools": [
                    {
                        "id": str(school.id),
                        "name": school.name,
                        "slug": school.slug,
                        "role": SchoolMembership.Role.OWNER,
                    }
                ],
            },
            status=status.HTTP_201_CREATED,
        )


class MySchoolsAPIView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        memberships = (
            SchoolMembership.objects.filter(
                user=request.user, is_active=True, school__is_active=True
            )
            .select_related("school")
            .order_by("school__name")
        )
        return Response([
            {
                "id": str(item.school_id),
                "name": item.school.name,
                "slug": item.school.slug,
                "role": item.role,
            }
            for item in memberships
        ])


class StudentViewSet(viewsets.ModelViewSet):
    serializer_class = StudentSerializer
    permission_classes = [IsAuthenticated, HasSchoolMembershipAndRole]

    def get_queryset(self):
        school_id = self.request.headers.get("X-School-ID")
        if not school_id:
            return Student.objects.none()
        return Student.objects.filter(
            school_id=school_id, school__is_active=True
        ).select_related("school")

    def destroy(self, request, *args, **kwargs):
        raise MethodNotAllowed(
            "DELETE",
            detail="Student records cannot be permanently deleted through the API. Archive them by setting status to inactive or withdrawn.",
        )

    def perform_create(self, serializer):
        membership = SchoolMembership.objects.get(
            user=self.request.user,
            school_id=self.request.headers.get("X-School-ID"),
            school__is_active=True,
            is_active=True,
            role__in=[SchoolMembership.Role.OWNER, SchoolMembership.Role.ADMIN],
        )
        serializer.save(school=membership.school)


from .models import (
    AcademicYear, AdmissionApplication, Assessment, AttendanceRecord,
    AuditEvent, ClassEnrollment, ClassSubject, FeeInvoice, FeePayment,
    GradeEntry, Guardian, SchoolClass, SchoolNotification, StaffProfile,
    StudentGuardian, Subject, TimetableSlot, SchoolAnnouncement,
)
from .serializers import (
    AcademicYearSerializer, AdmissionApplicationSerializer, AssessmentSerializer,
    AttendanceRecordSerializer, AuditEventSerializer, ClassEnrollmentSerializer,
    ClassSubjectSerializer, FeeInvoiceSerializer, FeePaymentSerializer,
    GradeEntrySerializer, GuardianSerializer, SchoolClassSerializer,
    SchoolNotificationSerializer, StaffProfileSerializer, StudentGuardianSerializer,
    SubjectSerializer, TimetableSlotSerializer, SchoolAnnouncementSerializer,
)


class SchoolScopedViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated, HasSchoolMembershipAndRole]
    write_roles = {SchoolMembership.Role.OWNER, SchoolMembership.Role.ADMIN}

    def get_school(self):
        return School.objects.get(
            pk=self.request.headers.get("X-School-ID"),
            is_active=True,
            memberships__user=self.request.user,
            memberships__is_active=True,
        )

    def get_queryset(self):
        school_id = self.request.headers.get("X-School-ID")
        if not school_id:
            return self.queryset.none()
        return self.queryset.filter(school_id=school_id)

    def get_serializer_context(self):
        context = super().get_serializer_context()
        context["school_id"] = self.request.headers.get("X-School-ID")
        return context

    def perform_create(self, serializer):
        school = self.get_school()
        instance = serializer.save(school=school)
        AuditEvent.objects.create(
            school=school, actor=self.request.user, action="created",
            object_type=instance.__class__.__name__, object_id=str(instance.pk),
        )

    def perform_update(self, serializer):
        instance = serializer.save()
        AuditEvent.objects.create(
            school=instance.school, actor=self.request.user, action="updated",
            object_type=instance.__class__.__name__, object_id=str(instance.pk),
        )


class SchoolAnnouncementViewSet(SchoolScopedViewSet):
    queryset = SchoolAnnouncement.objects.select_related("created_by", "published_by").all()
    serializer_class = SchoolAnnouncementSerializer
    read_roles = {
        SchoolMembership.Role.OWNER, SchoolMembership.Role.ADMIN,
        SchoolMembership.Role.TEACHER, SchoolMembership.Role.STUDENT,
        SchoolMembership.Role.GUARDIAN,
    }
    write_roles = {
        SchoolMembership.Role.OWNER, SchoolMembership.Role.ADMIN,
        SchoolMembership.Role.TEACHER,
    }

    def get_queryset(self):
        queryset = super().get_queryset()
        school_id = self.request.headers.get("X-School-ID")
        role = SchoolMembership.objects.filter(
            user=self.request.user, school_id=school_id,
            is_active=True, school__is_active=True,
        ).values_list("role", flat=True).first()
        if role in {SchoolMembership.Role.OWNER, SchoolMembership.Role.ADMIN}:
            return queryset
        published = queryset.filter(
            status=SchoolAnnouncement.Status.PUBLISHED,
            published_at__lte=timezone.now(),
        ).filter(models.Q(expires_at__isnull=True) | models.Q(expires_at__gt=timezone.now()))
        if role == SchoolMembership.Role.TEACHER:
            return published.filter(
                audience__in=[SchoolAnnouncement.Audience.ALL_SCHOOL,
                              SchoolAnnouncement.Audience.TEACHERS]
            ) | queryset.filter(
                status=SchoolAnnouncement.Status.DRAFT, created_by=self.request.user
            )
        audience = (
            SchoolAnnouncement.Audience.STUDENTS
            if role == SchoolMembership.Role.STUDENT
            else SchoolAnnouncement.Audience.PARENTS_GUARDIANS
        )
        return queryset.filter(
            status=SchoolAnnouncement.Status.PUBLISHED,
            published_at__lte=timezone.now(),
            audience__in=[SchoolAnnouncement.Audience.ALL_SCHOOL, audience],
        ).filter(models.Q(expires_at__isnull=True) | models.Q(expires_at__gt=timezone.now()))

    def perform_create(self, serializer):
        school = self.get_school()
        role = SchoolMembership.objects.get(
            user=self.request.user, school=school, is_active=True
        ).role
        requested_status = serializer.validated_data.get("status", SchoolAnnouncement.Status.DRAFT)
        if requested_status != SchoolAnnouncement.Status.DRAFT and role not in {
            SchoolMembership.Role.OWNER, SchoolMembership.Role.ADMIN
        }:
            raise DRFValidationError({"status": "Only school owners and administrators can publish announcements."})
        extra = {"created_by": self.request.user}
        if requested_status == SchoolAnnouncement.Status.PUBLISHED:
            extra.update(published_by=self.request.user, published_at=timezone.now())
        instance = serializer.save(school=school, **extra)
        AuditEvent.objects.create(
            school=school, actor=self.request.user, action="announcement_created",
            object_type="SchoolAnnouncement", object_id=str(instance.pk),
            details={"status": instance.status, "audience": instance.audience},
        )

    def perform_update(self, serializer):
        instance = self.get_object()
        role = SchoolMembership.objects.get(
            user=self.request.user, school=instance.school, is_active=True
        ).role
        requested_status = serializer.validated_data.get("status", instance.status)
        privileged = role in {SchoolMembership.Role.OWNER, SchoolMembership.Role.ADMIN}
        if instance.status != SchoolAnnouncement.Status.DRAFT and not privileged:
            raise DRFValidationError("Only school owners and administrators can edit a published or archived announcement.")
        if requested_status != SchoolAnnouncement.Status.DRAFT and not privileged:
            raise DRFValidationError({"status": "Only school owners and administrators can publish or archive announcements."})
        extra = {}
        if requested_status == SchoolAnnouncement.Status.PUBLISHED and instance.published_at is None:
            extra.update(published_at=timezone.now(), published_by=self.request.user)
        updated = serializer.save(**extra)
        action = "announcement_published" if requested_status == SchoolAnnouncement.Status.PUBLISHED else "announcement_updated"
        if requested_status == SchoolAnnouncement.Status.ARCHIVED:
            action = "announcement_archived"
        AuditEvent.objects.create(
            school=updated.school, actor=self.request.user, action=action,
            object_type="SchoolAnnouncement", object_id=str(updated.pk),
            details={"status": updated.status, "audience": updated.audience},
        )

    def perform_destroy(self, instance):
        raise MethodNotAllowed("DELETE", detail="Announcements are archived to preserve their audit history.")


class AdmissionApplicationViewSet(SchoolScopedViewSet):
    queryset = AdmissionApplication.objects.all()
    serializer_class = AdmissionApplicationSerializer


class GuardianViewSet(SchoolScopedViewSet):
    queryset = Guardian.objects.all()
    serializer_class = GuardianSerializer


class StudentGuardianViewSet(SchoolScopedViewSet):
    queryset = StudentGuardian.objects.select_related("student", "guardian").all()
    serializer_class = StudentGuardianSerializer


class AcademicYearViewSet(SchoolScopedViewSet):
    queryset = AcademicYear.objects.all()
    serializer_class = AcademicYearSerializer


class SchoolClassViewSet(SchoolScopedViewSet):
    queryset = SchoolClass.objects.select_related("academic_year").all()
    serializer_class = SchoolClassSerializer


class SubjectViewSet(SchoolScopedViewSet):
    queryset = Subject.objects.all()
    serializer_class = SubjectSerializer


class ClassSubjectViewSet(SchoolScopedViewSet):
    queryset = ClassSubject.objects.select_related("school_class", "subject").all()
    serializer_class = ClassSubjectSerializer


class TimetableSlotViewSet(SchoolScopedViewSet):
    queryset = TimetableSlot.objects.select_related("class_subject").all()
    serializer_class = TimetableSlotSerializer


class ClassEnrollmentViewSet(SchoolScopedViewSet):
    queryset = ClassEnrollment.objects.select_related("student", "school_class").all()
    serializer_class = ClassEnrollmentSerializer


class BulkAttendanceAPIView(APIView):
    """Save a complete class register as one validated database transaction."""

    permission_classes = [IsAuthenticated, HasSchoolMembershipAndRole]
    write_roles = {
        SchoolMembership.Role.OWNER,
        SchoolMembership.Role.ADMIN,
        SchoolMembership.Role.TEACHER,
    }

    def post(self, request):
        school_id = request.headers.get("X-School-ID")
        class_id = request.data.get("school_class")
        attendance_date = parse_date(str(request.data.get("attendance_date", "")))
        records = request.data.get("records")

        if not class_id or attendance_date is None:
            return Response(
                {"detail": "A valid school_class and attendance_date are required."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if not isinstance(records, list) or not records or len(records) > 500:
            return Response(
                {"detail": "Provide between 1 and 500 attendance records."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            UUID(str(class_id))
        except (ValueError, TypeError, AttributeError):
            return Response(
                {"detail": "The selected class identifier is invalid."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        school_class = SchoolClass.objects.filter(
            pk=class_id, school_id=school_id
        ).first()
        if school_class is None:
            return Response(
                {"detail": "The selected class does not belong to this school."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        student_ids = []
        allowed_statuses = set(AttendanceRecord.Status.values)
        for row in records:
            if not isinstance(row, dict):
                return Response(
                    {"detail": "Each attendance record must be an object."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            student_id = str(row.get("student", "")).strip()
            attendance_status = row.get("status")
            if not student_id or attendance_status not in allowed_statuses:
                return Response(
                    {"detail": "Each record needs a valid student and attendance status."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            try:
                UUID(student_id)
            except (ValueError, TypeError, AttributeError):
                return Response(
                    {"detail": "A student identifier is invalid."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            student_ids.append(student_id)

        if len(student_ids) != len(set(student_ids)):
            return Response(
                {"detail": "A student can appear only once in a register."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        students = {
            str(student.pk): student
            for student in Student.objects.filter(
                pk__in=student_ids,
                school_id=school_id,
                status=Student.Status.ACTIVE,
            )
        }
        if len(students) != len(student_ids):
            return Response(
                {"detail": "One or more students are inactive or do not belong to this school."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        enrolled_student_ids = set(
            ClassEnrollment.objects.filter(
                school_id=school_id, school_class=school_class, is_active=True
            ).values_list("student_id", flat=True)
        )
        if enrolled_student_ids:
            roster_student_ids = {str(student_id) for student_id in enrolled_student_ids}
        else:
            normalized_grade = str(school_class.grade_level).replace("Grade", "").strip().casefold()
            normalized_section = str(school_class.section).strip().casefold()
            roster_student_ids = {
                str(student.pk)
                for student in students.values()
                if str(student.grade).replace("Grade", "").strip().casefold() == normalized_grade
                and (
                    not normalized_section
                    or str(student.section).strip().casefold() == normalized_section
                )
            }

        if not set(student_ids).issubset(roster_student_ids):
            return Response(
                {"detail": "Every learner must be actively enrolled in this class or match its grade and section."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        conflicting_class = AttendanceRecord.objects.filter(
            school_id=school_id,
            student_id__in=student_ids,
            attendance_date=attendance_date,
        ).exclude(school_class=school_class).exists()
        if conflicting_class:
            return Response(
                {"detail": "At least one student already has attendance recorded in another class for this date."},
                status=status.HTTP_409_CONFLICT,
            )

        with transaction.atomic():
            for row in records:
                student = students[str(row["student"])]
                AttendanceRecord.objects.update_or_create(
                    school_id=school_id,
                    student=student,
                    attendance_date=attendance_date,
                    defaults={
                        "school_class": school_class,
                        "status": row["status"],
                        "note": str(row.get("note", ""))[:240],
                        "marked_by": request.user,
                    },
                )

            AuditEvent.objects.create(
                school_id=school_id,
                actor=request.user,
                action="attendance_register_saved",
                object_type="AttendanceRecord",
                object_id=attendance_date.isoformat(),
                details={
                    "school_class": str(school_class.pk),
                    "attendance_date": attendance_date.isoformat(),
                    "record_count": len(records),
                },
            )

        return Response(
            {"status": "saved", "saved_count": len(records)},
            status=status.HTTP_200_OK,
        )


class AttendanceRecordViewSet(SchoolScopedViewSet):
    queryset = AttendanceRecord.objects.select_related("student", "school_class").all()
    serializer_class = AttendanceRecordSerializer
    write_roles = {SchoolMembership.Role.OWNER, SchoolMembership.Role.ADMIN, SchoolMembership.Role.TEACHER}


class AssessmentViewSet(SchoolScopedViewSet):
    queryset = Assessment.objects.select_related("class_subject").all()
    serializer_class = AssessmentSerializer
    write_roles = {SchoolMembership.Role.OWNER, SchoolMembership.Role.ADMIN, SchoolMembership.Role.TEACHER}


class GradeEntryViewSet(SchoolScopedViewSet):
    queryset = GradeEntry.objects.select_related("assessment", "student").all()
    serializer_class = GradeEntrySerializer
    write_roles = {SchoolMembership.Role.OWNER, SchoolMembership.Role.ADMIN, SchoolMembership.Role.TEACHER}


class StaffProfileViewSet(SchoolScopedViewSet):
    queryset = StaffProfile.objects.all()
    serializer_class = StaffProfileSerializer


class FeeInvoiceViewSet(SchoolScopedViewSet):
    read_roles = {SchoolMembership.Role.OWNER, SchoolMembership.Role.ADMIN}
    queryset = FeeInvoice.objects.select_related("student").all()
    serializer_class = FeeInvoiceSerializer


class FeePaymentViewSet(SchoolScopedViewSet):
    read_roles = {SchoolMembership.Role.OWNER, SchoolMembership.Role.ADMIN}
    queryset = FeePayment.objects.select_related("invoice").all()
    serializer_class = FeePaymentSerializer


class SchoolNotificationViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = SchoolNotificationSerializer
    permission_classes = [IsAuthenticated, HasSchoolMembershipAndRole]

    def get_queryset(self):
        school_id = self.request.headers.get("X-School-ID")
        if not school_id:
            return SchoolNotification.objects.none()
        return SchoolNotification.objects.filter(school_id=school_id).filter(
            models.Q(recipient=self.request.user) | models.Q(recipient__isnull=True)
        )


class AuditEventViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = AuditEvent.objects.select_related("actor").all()
    serializer_class = AuditEventSerializer
    permission_classes = [IsAuthenticated, HasSchoolMembershipAndRole]

    def get_queryset(self):
        school_id = self.request.headers.get("X-School-ID")
        if not school_id:
            return AuditEvent.objects.none()
        return AuditEvent.objects.filter(school_id=school_id)
