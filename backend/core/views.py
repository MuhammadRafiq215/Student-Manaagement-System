from uuid import UUID, uuid4
from decimal import Decimal, InvalidOperation

from django.contrib.auth import get_user_model
from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.cache import cache
from django.db import DatabaseError, connection, transaction
from django.utils.text import slugify
from django.utils.dateparse import parse_date
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action
from django.db import models
from rest_framework.authtoken.models import Token
from rest_framework.exceptions import MethodNotAllowed, ValidationError as DRFValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from .models import (OperationalRecord, AcademicPeriod, AcademicYear, Assessment, AttendanceRecord, AuditEvent, Campus, Department, StaffProfile, ClassEnrollment, ClassSubject, GradeEntry, GradingBand, GradingScale, ReportCard, ReportCardSubject, School, SchoolClass, SchoolMembership, Student, StudentGuardian)
from .permissions import HasSchoolMembershipAndRole
from .serializers import StudentSerializer, OperationalRecordSerializer, CampusSerializer, DepartmentSerializer, StaffProfileSerializer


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

        cache_probe = f"northstar-readiness-{uuid4().hex}"
        try:
            cache.set(cache_probe, "ok", timeout=10)
            cache_status = "ok" if cache.get(cache_probe) == "ok" else "unavailable"
            cache.delete(cache_probe)
        except Exception:
            cache_status = "unavailable"

        email_configured = bool(
            getattr(settings, "EMAIL_HOST", "")
            and getattr(settings, "EMAIL_HOST_USER", "")
            and getattr(settings, "EMAIL_HOST_PASSWORD", "")
            and getattr(settings, "DEFAULT_FROM_EMAIL", "")
        )
        if cache_status != "ok":
            return Response(
                {
                    "status": "error",
                    "service": "northstar-api",
                    "database": "ok",
                    "cache": cache_status,
                    "email_delivery": "configured" if email_configured else "not_configured",
                },
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        return Response(
            {
                "status": "ok",
                "service": "northstar-api",
                "database": "ok",
                "cache": cache_status,
                "email_delivery": "configured" if email_configured else "not_configured",
            }
        )


class LogoutAPIView(APIView):
    """Revoke the authenticated API token used by the current client."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        token = request.auth
        if isinstance(token, Token):
            token.delete()
        return Response({"detail": "You have been signed out."}, status=status.HTTP_200_OK)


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
        queryset = Student.objects.filter(
            school_id=school_id, school__is_active=True
        ).select_related("school")
        membership = SchoolMembership.objects.filter(
            user=self.request.user, school_id=school_id,
            is_active=True, school__is_active=True,
        ).only("role", "campus_id").first()
        if membership and membership.role == SchoolMembership.Role.TEACHER:
            queryset = queryset.filter(
                status=Student.Status.ACTIVE,
                class_enrollments__is_active=True,
                class_enrollments__school_class__class_subjects__teacher=self.request.user,
            )
            if membership.campus_id:
                queryset = queryset.filter(
                    class_enrollments__school_class__campus_id=membership.campus_id
                )
            queryset = queryset.distinct()
        return queryset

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
    GradeEntry, Guardian, SchoolClass, SchoolNotification, StaffProfile, Campus,
    StudentGuardian, Subject, TimetableSlot, SchoolAnnouncement,
)
from .serializers import (
    AcademicYearSerializer, AdmissionApplicationSerializer, AssessmentSerializer, CampusSerializer,
    AttendanceRecordSerializer, AuditEventSerializer, ClassEnrollmentSerializer,
    ClassSubjectSerializer, FeeInvoiceSerializer, FeePaymentSerializer,
    GradeEntrySerializer, GuardianSerializer, SchoolClassSerializer,
    SchoolNotificationSerializer, StaffProfileSerializer, StudentGuardianSerializer,
    SubjectSerializer, TimetableSlotSerializer, SchoolAnnouncementSerializer,
)


class SchoolScopedViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated, HasSchoolMembershipAndRole]
    write_roles = {SchoolMembership.Role.OWNER, SchoolMembership.Role.ADMIN, SchoolMembership.Role.PRINCIPAL}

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
        queryset = self.queryset.filter(school_id=school_id)
        membership = SchoolMembership.objects.filter(
            user=self.request.user, school_id=school_id, is_active=True,
            school__is_active=True,
        ).only("role", "campus_id", "department_id").first()
        if membership and membership.role == SchoolMembership.Role.DEPARTMENT_HEAD:
            department_filters = {
                "StaffProfile": "department_record_id",
                "Department": "id",
                "SchoolClass": "class_subjects__teacher__staff_profiles__department_record_id",
                "ClassSubject": "teacher__staff_profiles__department_record_id",
                "TimetableSlot": "class_subject__teacher__staff_profiles__department_record_id",
                "Assessment": "class_subject__teacher__staff_profiles__department_record_id",
                "Assignment": "class_subject__teacher__staff_profiles__department_record_id",
                "GradeEntry": "assessment__class_subject__teacher__staff_profiles__department_record_id",
                "AttendanceRecord": "school_class__class_subjects__teacher__staff_profiles__department_record_id",
                "ClassEnrollment": "school_class__class_subjects__teacher__staff_profiles__department_record_id",
                "Student": "class_enrollments__school_class__class_subjects__teacher__staff_profiles__department_record_id",
                "ReportCard": "school_class__class_subjects__teacher__staff_profiles__department_record_id",
            }
            lookup = department_filters.get(queryset.model.__name__)
            queryset = (
                queryset.filter(**{lookup: membership.department_id}).distinct()
                if lookup and membership.department_id else queryset.none()
            )
        if membership and membership.role == SchoolMembership.Role.TEACHER:
            model_name = queryset.model.__name__
            campus_filters = {
                "StaffProfile": "campus_id",
                "SchoolClass": "campus_id",
                "ClassSubject": "school_class__campus_id",
                "TimetableSlot": "class_subject__school_class__campus_id",
                "ClassEnrollment": "school_class__campus_id",
                "AttendanceRecord": "school_class__campus_id",
                "Assessment": "class_subject__school_class__campus_id",
                "Assignment": "class_subject__school_class__campus_id",
                "GradeEntry": "assessment__class_subject__school_class__campus_id",
                "ReportCard": "school_class__campus_id",
                "Student": "class_enrollments__school_class__campus_id",
            }
            lookup = campus_filters.get(model_name)
            if lookup:
                if membership.campus_id:
                    queryset = queryset.filter(**{lookup: membership.campus_id})
                else:
                    # A teacher may be assigned to classes before the school
                    # has assigned them a physical campus. In that case,
                    # scope academic records by their actual teaching
                    # assignments instead of hiding all assigned records or
                    # exposing the entire school's data.
                    teacher_filters = {
                        "StaffProfile": "user",
                        "SchoolClass": "class_subjects__teacher",
                        "ClassSubject": "teacher",
                        "TimetableSlot": "class_subject__teacher",
                        "ClassEnrollment": "school_class__class_subjects__teacher",
                        "AttendanceRecord": "school_class__class_subjects__teacher",
                        "Assessment": "class_subject__teacher",
                        "Assignment": "class_subject__teacher",
                        "GradeEntry": "assessment__class_subject__teacher",
                        "Student": "class_enrollments__school_class__class_subjects__teacher",
                    }
                    teacher_lookup = teacher_filters.get(model_name)
                    queryset = (
                        queryset.filter(**{teacher_lookup: self.request.user})
                        if teacher_lookup else queryset.none()
                    )
                if model_name in {"SchoolClass", "ClassSubject", "TimetableSlot", "ClassEnrollment", "AttendanceRecord", "Assessment", "Assignment", "GradeEntry", "Student"}:
                    queryset = queryset.distinct()
        return queryset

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
        SchoolMembership.Role.OWNER, SchoolMembership.Role.ADMIN, SchoolMembership.Role.PRINCIPAL,
        SchoolMembership.Role.TEACHER, SchoolMembership.Role.STUDENT,
        SchoolMembership.Role.GUARDIAN,
    }
    write_roles = {
        SchoolMembership.Role.OWNER, SchoolMembership.Role.ADMIN, SchoolMembership.Role.PRINCIPAL,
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
    queryset = AdmissionApplication.objects.select_related("student").all()
    serializer_class = AdmissionApplicationSerializer

    def perform_update(self, serializer):
        instance = serializer.save()
        if instance.status == AdmissionApplication.Status.SUBMITTED and instance.submitted_at is None:
            instance.submitted_at = timezone.now()
            instance.save(update_fields=["submitted_at", "updated_at"])
        AuditEvent.objects.create(
            school=instance.school, actor=self.request.user, action="updated",
            object_type="AdmissionApplication", object_id=str(instance.pk),
            details={"status": instance.status},
        )

    @action(detail=True, methods=["post"], url_path="enroll")
    @transaction.atomic
    def enroll(self, request, pk=None):
        application = self.get_object()
        if application.status != AdmissionApplication.Status.ACCEPTED:
            return Response({"detail": "Only an accepted application can be enrolled."}, status=status.HTTP_409_CONFLICT)
        if application.student_id:
            return Response({"detail": "This application is already linked to a student record."}, status=status.HTTP_409_CONFLICT)
        if Student.objects.filter(school=application.school, admission_number=application.application_number).exists():
            return Response({"detail": "The application number is already used as a student admission number. Resolve the duplicate before enrolment."}, status=status.HTTP_409_CONFLICT)
        student = Student.objects.create(
            school=application.school,
            admission_number=application.application_number,
            first_name=application.applicant_first_name,
            last_name=application.applicant_last_name,
            grade=application.applying_for_grade,
            joined_on=timezone.localdate(),
            status=Student.Status.ACTIVE,
        )
        guardian, _ = Guardian.objects.get_or_create(
            school=application.school,
            email=application.guardian_email.strip().lower(),
            defaults={
                "full_name": application.guardian_name,
                "phone": application.guardian_phone,
                "relationship": "Parent / Guardian",
            },
        )
        StudentGuardian.objects.get_or_create(
            school=application.school, student=student, guardian=guardian,
            defaults={"is_primary": True, "receives_academic_updates": True, "receives_billing_updates": True},
        )
        application.student = student
        application.status = AdmissionApplication.Status.ENROLLED
        application.save(update_fields=["student", "status", "updated_at"])
        AuditEvent.objects.create(
            school=application.school, actor=request.user, action="admission_enrolled",
            object_type="AdmissionApplication", object_id=str(application.pk),
            details={"student_id": str(student.pk), "admission_number": student.admission_number},
        )
        return Response({"detail": "Student record and primary guardian link created.", "student_id": str(student.pk), "admission_number": student.admission_number}, status=status.HTTP_201_CREATED)


def teacher_assigned_students(request, school_id):
    """Students with an active enrolment in a class assigned to this teacher."""
    membership = SchoolMembership.objects.filter(
        user=request.user, school_id=school_id,
        is_active=True, school__is_active=True,
    ).only("campus_id").first()
    queryset = Student.objects.filter(
        school_id=school_id,
        status=Student.Status.ACTIVE,
        class_enrollments__is_active=True,
        class_enrollments__school_class__class_subjects__teacher=request.user,
    )
    if membership and membership.campus_id:
        queryset = queryset.filter(
            class_enrollments__school_class__campus_id=membership.campus_id
        )
    return queryset.distinct()


class GuardianViewSet(SchoolScopedViewSet):
    queryset = Guardian.objects.all()
    serializer_class = GuardianSerializer
    write_roles = SchoolScopedViewSet.write_roles | {SchoolMembership.Role.TEACHER}

    def get_queryset(self):
        queryset = super().get_queryset()
        school_id = self.request.headers.get("X-School-ID")
        membership = SchoolMembership.objects.filter(
            user=self.request.user, school_id=school_id,
            is_active=True, school__is_active=True,
        ).only("role").first()
        if membership and membership.role == SchoolMembership.Role.TEACHER:
            queryset = queryset.filter(
                student_links__student__in=teacher_assigned_students(self.request, school_id)
            ).distinct()
        return queryset


class StudentGuardianViewSet(SchoolScopedViewSet):
    queryset = StudentGuardian.objects.select_related("student", "guardian").all()
    serializer_class = StudentGuardianSerializer
    write_roles = SchoolScopedViewSet.write_roles | {SchoolMembership.Role.TEACHER}

    def get_queryset(self):
        queryset = super().get_queryset()
        school_id = self.request.headers.get("X-School-ID")
        membership = SchoolMembership.objects.filter(
            user=self.request.user, school_id=school_id,
            is_active=True, school__is_active=True,
        ).only("role").first()
        if membership and membership.role == SchoolMembership.Role.TEACHER:
            queryset = queryset.filter(
                student__in=teacher_assigned_students(self.request, school_id)
            )
        return queryset

    def perform_create(self, serializer):
        membership = SchoolMembership.objects.get(
            user=self.request.user,
            school_id=self.request.headers.get("X-School-ID"),
            is_active=True,
            school__is_active=True,
        )
        student = serializer.validated_data["student"]
        if membership.role == SchoolMembership.Role.TEACHER and not teacher_assigned_students(
            self.request, membership.school_id
        ).filter(pk=student.pk).exists():
            from rest_framework.exceptions import PermissionDenied
            raise PermissionDenied("You can only link guardians to students in your assigned teaching classes.")
        super().perform_create(serializer)


class GuardianAccountLinkAPIView(APIView):
    """Link an existing account after a school administrator verifies the guardian offline."""
    permission_classes = [IsAuthenticated, HasSchoolMembershipAndRole]
    write_roles = {SchoolMembership.Role.OWNER, SchoolMembership.Role.ADMIN}
    read_roles = {SchoolMembership.Role.OWNER, SchoolMembership.Role.ADMIN}

    @transaction.atomic
    def post(self, request, guardian_id):
        if request.data.get("confirm_identity") is not True:
            return Response(
                {"detail": "A school administrator must confirm that the guardian's identity and email were verified using the school's approved process."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        school_id = request.headers.get("X-School-ID")
        guardian = Guardian.objects.select_for_update().filter(
            pk=guardian_id, school_id=school_id, school__is_active=True
        ).first()
        if guardian is None:
            return Response({"detail": "Guardian record not found."}, status=status.HTTP_404_NOT_FOUND)
        if not guardian.email.strip():
            return Response(
                {"detail": "Add the guardian's verified email address to the school record before linking an account."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        if guardian.user_id:
            return Response(
                {"detail": "This guardian record is already linked to an account."},
                status=status.HTTP_409_CONFLICT,
            )

        User = get_user_model()
        matching_users = list(
            User.objects.filter(email__iexact=guardian.email.strip(), is_active=True).order_by("pk")[:2]
        )
        if len(matching_users) != 1:
            return Response(
                {"detail": "Exactly one active account must match the guardian email. Ask the guardian to create an account or resolve duplicate email records first."},
                status=status.HTTP_404_NOT_FOUND if not matching_users else status.HTTP_409_CONFLICT,
            )
        user = matching_users[0]

        if Guardian.objects.filter(school_id=school_id, user=user).exists():
            return Response(
                {"detail": "This account is already linked to another guardian record in this school."},
                status=status.HTTP_409_CONFLICT,
            )

        membership = SchoolMembership.objects.select_for_update().filter(
            user=user, school_id=school_id
        ).first()
        if membership and membership.role != SchoolMembership.Role.GUARDIAN:
            return Response(
                {"detail": "This account already has a different role in this school. Ask a school owner to resolve the membership first."},
                status=status.HTTP_409_CONFLICT,
            )

        guardian.user = user
        guardian.save(update_fields=["user", "updated_at"])
        if membership is None:
            SchoolMembership.objects.create(
                user=user, school_id=school_id, role=SchoolMembership.Role.GUARDIAN,
                is_active=True,
            )
        elif not membership.is_active:
            membership.is_active = True
            membership.save(update_fields=["is_active"])

        AuditEvent.objects.create(
            school=guardian.school,
            actor=request.user,
            action="guardian_account_linked",
            object_type="Guardian",
            object_id=str(guardian.pk),
            details={"linked_user_id": str(user.pk), "identity_confirmed_by_admin": True},
        )
        return Response(
            {
                "guardian_id": str(guardian.pk),
                "school_id": str(guardian.school_id),
                "membership_role": SchoolMembership.Role.GUARDIAN,
                "linked": True,
            },
            status=status.HTTP_200_OK,
        )


class GuardianPortalAPIView(APIView):
    """Return only the signed-in guardian's linked children and permitted updates."""
    permission_classes = [IsAuthenticated, HasSchoolMembershipAndRole]
    read_roles = {SchoolMembership.Role.GUARDIAN}
    write_roles = set()

    def get(self, request):
        school_id = request.headers.get("X-School-ID")
        guardians = Guardian.objects.filter(
            school_id=school_id, school__is_active=True, user=request.user
        )
        if not guardians.exists():
            return Response(
                {"detail": "Your guardian account has not been linked to a school guardian record yet."},
                status=status.HTTP_403_FORBIDDEN,
            )

        links = StudentGuardian.objects.filter(
            school_id=school_id,
            guardian__in=guardians,
            guardian__school_id=school_id,
            student__school_id=school_id,
        ).select_related("student", "guardian").order_by("-is_primary", "student__last_name")

        children = []
        for link in links:
            student = link.student
            if student.status != Student.Status.ACTIVE:
                continue

            attendance_summary = None
            if link.receives_academic_updates:
                counts = {
                    row["status"]: row["total"]
                    for row in AttendanceRecord.objects.filter(
                        school_id=school_id, student_id=student.pk, school_class__school_id=school_id
                    ).values("status").annotate(total=models.Count("id"))
                }
                total = sum(counts.values())
                attended = counts.get(AttendanceRecord.Status.PRESENT, 0) + counts.get(AttendanceRecord.Status.LATE, 0)
                attendance_summary = {
                    "total_sessions": total,
                    "present": counts.get(AttendanceRecord.Status.PRESENT, 0),
                    "absent": counts.get(AttendanceRecord.Status.ABSENT, 0),
                    "late": counts.get(AttendanceRecord.Status.LATE, 0),
                    "excused": counts.get(AttendanceRecord.Status.EXCUSED, 0),
                    "attendance_rate": round(attended / total * 100, 1) if total else None,
                }

            invoices = FeeInvoice.objects.filter(
                school_id=school_id, student_id=student.pk,
            ).exclude(status=FeeInvoice.Status.VOID).order_by("-due_date")
            invoice_summaries = []
            for invoice in invoices:
                received = FeePayment.objects.filter(
                    school_id=school_id, invoice=invoice,
                ).aggregate(total=models.Sum("amount"))["total"] or 0
                balance = max(invoice.amount_due - received, 0)
                invoice_summaries.append({
                    "id": str(invoice.pk),
                    "invoice_number": invoice.invoice_number,
                    "description": invoice.description,
                    "amount_due": str(invoice.amount_due),
                    "amount_paid": f"{received:.2f}",
                    "balance": f"{balance:.2f}",
                    "due_date": invoice.due_date.isoformat(),
                    "status": invoice.status,
                    "payments": list(FeePayment.objects.filter(
                        school_id=school_id, invoice=invoice,
                    ).order_by("paid_on").values(
                        "amount", "paid_on", "method", "reference"
                    )),
                })

            children.append({
                "id": str(student.pk),
                "admission_number": student.admission_number,
                "first_name": student.first_name,
                "last_name": student.last_name,
                "grade": student.grade,
                "section": student.section,
                "relationship": link.guardian.relationship,
                "is_primary_contact": link.is_primary,
                "academic_updates_enabled": link.receives_academic_updates,
                "attendance": attendance_summary,
                "fee_invoices": invoice_summaries,
            })

        announcements = list(
            SchoolAnnouncement.objects.filter(
                school_id=school_id,
                status=SchoolAnnouncement.Status.PUBLISHED,
                published_at__lte=timezone.now(),
                audience__in=[
                    SchoolAnnouncement.Audience.ALL_SCHOOL,
                    SchoolAnnouncement.Audience.PARENTS_GUARDIANS,
                ],
            ).filter(
                models.Q(expires_at__isnull=True) | models.Q(expires_at__gt=timezone.now())
            ).order_by("-published_at").values(
                "id", "title", "message", "category", "published_at", "expires_at"
            )[:20]
        )
        for item in announcements:
            item["id"] = str(item["id"])

        return Response({
            "children": children,
            "announcements": announcements,
        })


class CampusViewSet(SchoolScopedViewSet):
    queryset = Campus.objects.all()
    serializer_class = CampusSerializer
    read_roles = {SchoolMembership.Role.OWNER, SchoolMembership.Role.ADMIN, SchoolMembership.Role.PRINCIPAL, SchoolMembership.Role.DEPARTMENT_HEAD, SchoolMembership.Role.TEACHER}

    def get_queryset(self):
        queryset = super().get_queryset().filter(is_active=True)
        membership = SchoolMembership.objects.filter(
            user=self.request.user,
            school_id=self.request.headers.get("X-School-ID"),
            is_active=True,
        ).only("role", "campus_id").first()
        if membership and membership.role == SchoolMembership.Role.TEACHER:
            queryset = queryset.filter(pk=membership.campus_id) if membership.campus_id else queryset.none()
        return queryset

    def perform_destroy(self, instance):
        Campus.objects.filter(pk=instance.pk, school=instance.school).update(
            is_active=False, updated_at=timezone.now()
        )
        AuditEvent.objects.create(
            school=instance.school, actor=self.request.user,
            action="campus_deactivated", object_type="Campus",
            object_id=str(instance.pk),
        )


class StaffProfileViewSet(SchoolScopedViewSet):
    queryset = StaffProfile.objects.select_related("campus", "department_record", "user").prefetch_related("account_action_tokens").all()
    serializer_class = StaffProfileSerializer
    read_roles = {SchoolMembership.Role.OWNER, SchoolMembership.Role.ADMIN, SchoolMembership.Role.PRINCIPAL, SchoolMembership.Role.DEPARTMENT_HEAD}

    def get_queryset(self):
        queryset = super().get_queryset().filter(is_active=True)
        membership = SchoolMembership.objects.filter(
            user=self.request.user, school_id=self.request.headers.get("X-School-ID"), is_active=True,
        ).only("role", "department_id").first()
        if membership and membership.role == SchoolMembership.Role.DEPARTMENT_HEAD:
            return queryset.filter(department_record_id=membership.department_id)
        return queryset

    def perform_destroy(self, instance):
        StaffProfile.objects.filter(pk=instance.pk, school=instance.school).update(
            is_active=False, updated_at=timezone.now()
        )
        AuditEvent.objects.create(
            school=instance.school, actor=self.request.user,
            action="staff_profile_deactivated", object_type="StaffProfile",
            object_id=str(instance.pk),
        )


class DepartmentViewSet(SchoolScopedViewSet):
    queryset = Department.objects.all()
    serializer_class = DepartmentSerializer
    read_roles = {SchoolMembership.Role.OWNER, SchoolMembership.Role.ADMIN, SchoolMembership.Role.PRINCIPAL, SchoolMembership.Role.DEPARTMENT_HEAD}

    def get_queryset(self):
        queryset = super().get_queryset().filter(is_active=True)
        membership = SchoolMembership.objects.filter(
            user=self.request.user, school_id=self.request.headers.get("X-School-ID"), is_active=True,
        ).only("role", "department_id").first()
        if membership and membership.role == SchoolMembership.Role.DEPARTMENT_HEAD:
            return queryset.filter(pk=membership.department_id) if membership.department_id else queryset.none()
        return queryset

    def perform_destroy(self, instance):
        Department.objects.filter(pk=instance.pk, school=instance.school).update(
            is_active=False, updated_at=timezone.now()
        )
        AuditEvent.objects.create(
            school=instance.school, actor=self.request.user,
            action="department_deactivated", object_type="Department",
            object_id=str(instance.pk),
        )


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

    def get_queryset(self):
        queryset = super().get_queryset()
        role = SchoolMembership.objects.filter(
            user=self.request.user,
            school_id=self.request.headers.get("X-School-ID"),
            is_active=True,
        ).values_list("role", flat=True).first()
        if role == SchoolMembership.Role.TEACHER:
            return queryset.filter(teacher=self.request.user)
        return queryset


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
        SchoolMembership.Role.PRINCIPAL,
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

        membership = SchoolMembership.objects.get(
            user=request.user,
            school_id=school_id,
            is_active=True,
            school__is_active=True,
        )
        if membership.role == SchoolMembership.Role.TEACHER:
            assigned_to_class = ClassSubject.objects.filter(
                school_id=school_id,
                school_class=school_class,
                teacher=request.user,
            ).exists()
            if not assigned_to_class:
                return Response(
                    {"detail": "Teachers can mark attendance only for classes where they have a subject assignment."},
                    status=status.HTTP_403_FORBIDDEN,
                )
            if membership.campus_id and school_class.campus_id != membership.campus_id:
                return Response(
                    {"detail": "The selected class is outside your assigned campus."},
                    status=status.HTTP_403_FORBIDDEN,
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
    write_roles = {SchoolMembership.Role.OWNER, SchoolMembership.Role.ADMIN, SchoolMembership.Role.PRINCIPAL, SchoolMembership.Role.TEACHER}


class AssessmentViewSet(SchoolScopedViewSet):
    queryset = Assessment.objects.select_related("class_subject", "class_subject__school_class").all()
    serializer_class = AssessmentSerializer
    write_roles = {SchoolMembership.Role.OWNER, SchoolMembership.Role.ADMIN, SchoolMembership.Role.TEACHER}

    def get_queryset(self):
        queryset = super().get_queryset()
        role = SchoolMembership.objects.filter(
            user=self.request.user,
            school_id=self.request.headers.get("X-School-ID"),
            is_active=True,
        ).values_list("role", flat=True).first()
        if role == SchoolMembership.Role.TEACHER:
            return queryset.filter(class_subject__teacher=self.request.user)
        return queryset


class GradeEntryViewSet(SchoolScopedViewSet):
    queryset = GradeEntry.objects.select_related("assessment", "student").all()
    serializer_class = GradeEntrySerializer
    write_roles = {SchoolMembership.Role.OWNER, SchoolMembership.Role.ADMIN, SchoolMembership.Role.TEACHER}

    def get_queryset(self):
        queryset = super().get_queryset()
        role = SchoolMembership.objects.filter(
            user=self.request.user,
            school_id=self.request.headers.get("X-School-ID"),
            is_active=True,
        ).values_list("role", flat=True).first()
        if role == SchoolMembership.Role.TEACHER:
            return queryset.filter(assessment__class_subject__teacher=self.request.user)
        return queryset


class BulkGradeEntryAPIView(APIView):
    """Validate and save one complete assessment gradebook atomically."""

    permission_classes = [IsAuthenticated, HasSchoolMembershipAndRole]
    write_roles = {
        SchoolMembership.Role.OWNER,
        SchoolMembership.Role.ADMIN,
        SchoolMembership.Role.TEACHER,
    }

    @transaction.atomic
    def post(self, request):
        school_id = request.headers.get("X-School-ID")
        assessment_id = str(request.data.get("assessment", "")).strip()
        records = request.data.get("records")

        try:
            UUID(assessment_id)
        except (ValueError, TypeError, AttributeError):
            return Response(
                {"detail": "A valid assessment identifier is required."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if not isinstance(records, list) or not records or len(records) > 500:
            return Response(
                {"detail": "Provide between 1 and 500 grade entries."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        assessment = Assessment.objects.select_related(
            "class_subject", "class_subject__school_class"
        ).filter(pk=assessment_id, school_id=school_id).first()
        if assessment is None:
            return Response(
                {"detail": "The assessment does not belong to this school."},
                status=status.HTTP_404_NOT_FOUND,
            )

        membership = SchoolMembership.objects.get(
            user=request.user, school_id=school_id, is_active=True
        )
        if membership.role == SchoolMembership.Role.TEACHER:
            if assessment.class_subject.teacher_id != request.user.id:
                return Response(
                    {"detail": "You are not assigned to this class subject."},
                    status=status.HTTP_403_FORBIDDEN,
                )
            school_class = assessment.class_subject.school_class
            if membership.campus_id and school_class.campus_id != membership.campus_id:
                return Response(
                    {"detail": "The selected assessment is outside your assigned campus."},
                    status=status.HTTP_403_FORBIDDEN,
                )

        parsed = []
        student_ids = []
        for row in records:
            if not isinstance(row, dict):
                return Response(
                    {"detail": "Each grade entry must be an object."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            student_id = str(row.get("student", "")).strip()
            try:
                UUID(student_id)
            except (ValueError, TypeError, AttributeError):
                return Response(
                    {"detail": "Every grade entry needs a valid student identifier."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            try:
                score = Decimal(str(row.get("score", "")))
            except (InvalidOperation, TypeError, ValueError):
                return Response(
                    {"detail": "Scores must be valid numbers."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            if (
                not score.is_finite()
                or score < 0
                or score > assessment.maximum_score
                or score != score.quantize(Decimal("0.01"))
                or score.as_tuple().exponent < -2
                or score.adjusted() > 5
            ):
                return Response(
                    {"detail": f"Scores must be between 0 and {assessment.maximum_score} with at most two decimal places."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            feedback = str(row.get("feedback", "") or "")
            if len(feedback) > 500:
                return Response(
                    {"detail": "Feedback must be 500 characters or fewer."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            student_ids.append(student_id)
            parsed.append((student_id, score, feedback))

        if len(student_ids) != len(set(student_ids)):
            return Response(
                {"detail": "A student can appear only once in a gradebook submission."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        students = {
            str(student.pk): student
            for student in Student.objects.filter(
                pk__in=student_ids, school_id=school_id,
                status=Student.Status.ACTIVE,
            )
        }
        if len(students) != len(student_ids):
            return Response(
                {"detail": "One or more students are inactive or do not belong to this school."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        school_class = assessment.class_subject.school_class
        active_enrolments = ClassEnrollment.objects.filter(
            school_id=school_id, school_class=school_class, is_active=True
        )
        has_enrolment_roster = active_enrolments.exists()
        if has_enrolment_roster:
            roster_ids = {
                str(value) for value in active_enrolments.values_list("student_id", flat=True)
            }
        else:
            grade_level = str(school_class.grade_level).replace("Grade", "").strip().casefold()
            section = str(school_class.section).strip().casefold()
            roster_ids = {
                student_id for student_id, student in students.items()
                if str(student.grade).replace("Grade", "").strip().casefold() == grade_level
                and (
                    not section
                    or str(student.section).strip().casefold() == section
                )
            }

        if not set(student_ids).issubset(roster_ids):
            return Response(
                {"detail": "Every learner must belong to the assessment's class roster."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        for student_id, score, feedback in parsed:
            GradeEntry.objects.update_or_create(
                school_id=school_id,
                assessment=assessment,
                student=students[student_id],
                defaults={"score": score, "feedback": feedback},
            )

        AuditEvent.objects.create(
            school_id=school_id,
            actor=request.user,
            action="gradebook_saved",
            object_type="Assessment",
            object_id=str(assessment.pk),
            details={"record_count": len(parsed)},
        )
        return Response(
            {"status": "saved", "saved_count": len(parsed)},
            status=status.HTTP_200_OK,
        )


class ReportCardSummaryAPIView(APIView):
    """Build permission-scoped progress summaries from recorded assessment results."""

    permission_classes = [IsAuthenticated, HasSchoolMembershipAndRole]
    read_roles = {
        SchoolMembership.Role.OWNER,
        SchoolMembership.Role.ADMIN,
        SchoolMembership.Role.PRINCIPAL,
        SchoolMembership.Role.TEACHER,
        SchoolMembership.Role.GUARDIAN,
    }

    def get(self, request):
        school_id = request.headers.get("X-School-ID")
        membership = SchoolMembership.objects.filter(
            user=request.user, school_id=school_id, is_active=True,
            school__is_active=True,
        ).first()
        if membership is None:
            return Response({"detail": "Active school membership required."}, status=403)

        year_id = request.query_params.get("academic_year")
        years = AcademicYear.objects.filter(school_id=school_id)
        if year_id:
            academic_year = years.filter(pk=year_id).first()
            if academic_year is None:
                return Response({"detail": "Academic year not found in this school."}, status=404)
        else:
            academic_year = years.filter(is_current=True).first() or years.order_by("-starts_on").first()

        if academic_year is None:
            return Response({"academic_year": None, "reports": []})

        student_queryset = Student.objects.filter(
            school_id=school_id, status=Student.Status.ACTIVE
        )
        if membership.role == SchoolMembership.Role.GUARDIAN:
            permitted_ids = StudentGuardian.objects.filter(
                school_id=school_id,
                guardian__school_id=school_id,
                guardian__user=request.user,
                receives_academic_updates=True,
                student__school_id=school_id,
            ).values_list("student_id", flat=True)
            student_queryset = student_queryset.filter(pk__in=permitted_ids)
        elif membership.role == SchoolMembership.Role.TEACHER:
            assigned_classes = SchoolClass.objects.filter(
                school_id=school_id,
                academic_year=academic_year,
                class_subjects__school_id=school_id,
                class_subjects__teacher=request.user,
            ).distinct()
            allowed_student_ids = set()
            for school_class in assigned_classes:
                active_roster = ClassEnrollment.objects.filter(
                    school_id=school_id,
                    school_class=school_class,
                    is_active=True,
                    student__school_id=school_id,
                )
                if active_roster.exists():
                    allowed_student_ids.update(
                        active_roster.values_list("student_id", flat=True)
                    )
                else:
                    grade_level = str(school_class.grade_level).replace("Grade", "").strip().casefold()
                    section = str(school_class.section).strip().casefold()
                    matching_students = student_queryset
                    for student in matching_students.only("id", "grade", "section"):
                        if (
                            str(student.grade).replace("Grade", "").strip().casefold() == grade_level
                            and (
                                not section
                                or str(student.section).strip().casefold() == section
                            )
                        ):
                            allowed_student_ids.add(student.pk)
            student_queryset = student_queryset.filter(pk__in=allowed_student_ids)
        else:
            requested_student = request.query_params.get("student")
            if requested_student:
                student_queryset = student_queryset.filter(pk=requested_student)

        students = list(student_queryset.order_by("last_name", "first_name"))
        student_by_id = {str(item.pk): item for item in students}
        if not student_by_id:
            return Response({
                "academic_year": {"id": str(academic_year.pk), "name": academic_year.name},
                "reports": [],
            })

        assessments = Assessment.objects.filter(
            school_id=school_id,
            class_subject__school_id=school_id,
            class_subject__school_class__school_id=school_id,
            class_subject__school_class__academic_year=academic_year,
            assessment_date__gte=academic_year.starts_on,
            assessment_date__lte=academic_year.ends_on,
        ).select_related("class_subject__subject")
        if membership.role == SchoolMembership.Role.TEACHER:
            assessments = assessments.filter(class_subject__teacher=request.user)

        entries = GradeEntry.objects.filter(
            school_id=school_id,
            assessment__in=assessments,
            student_id__in=list(student_by_id.keys()),
        ).select_related("assessment", "assessment__class_subject__subject", "student")

        grouped = {}
        for entry in entries:
            maximum = entry.assessment.maximum_score
            weight = entry.assessment.weight_percent
            if maximum <= 0 or weight <= 0:
                continue
            key = (str(entry.student_id), str(entry.assessment.class_subject.subject_id))
            bucket = grouped.setdefault(key, {
                "subject": entry.assessment.class_subject.subject.name,
                "weighted_points": Decimal("0"),
                "total_weight": Decimal("0"),
                "assessment_count": 0,
            })
            bucket["weighted_points"] += (entry.score / maximum * Decimal("100")) * weight
            bucket["total_weight"] += weight
            bucket["assessment_count"] += 1

        reports = {}
        for (student_id, _subject_id), bucket in grouped.items():
            if bucket["total_weight"] <= 0:
                continue
            report = reports.setdefault(student_id, {
                "student": {
                    "id": student_id,
                    "name": f"{student_by_id[student_id].first_name} {student_by_id[student_id].last_name}".strip(),
                    "admission_number": student_by_id[student_id].admission_number,
                    "grade": student_by_id[student_id].grade,
                    "section": student_by_id[student_id].section,
                },
                "subjects": [],
                "_subject_percentages": [],
                "assessments_recorded": 0,
            })
            percentage = bucket["weighted_points"] / bucket["total_weight"]
            report["subjects"].append({
                "subject": bucket["subject"],
                "percentage": round(float(percentage), 2),
                "assessments_recorded": bucket["assessment_count"],
            })
            report["_subject_percentages"].append(percentage)
            report["assessments_recorded"] += bucket["assessment_count"]

        output = []
        for report in reports.values():
            report["subjects"].sort(key=lambda item: item["subject"].casefold())
            report["overall_percentage"] = round(
                float(sum(report["_subject_percentages"], Decimal("0")) / len(report["_subject_percentages"])), 2
            ) if report["_subject_percentages"] else None
            report.pop("_subject_percentages")
            output.append(report)

        output.sort(key=lambda item: item["student"]["name"].casefold())
        return Response({
            "academic_year": {"id": str(academic_year.pk), "name": academic_year.name},
            "reports": output,
            "report_type": "progress_summary",
            "is_official_report_card": False,
        })


def _grade_for_percentage(scale, percentage):
    if percentage is None:
        return ""
    bands = list(scale.bands.all())
    for band in bands:
        if band.minimum_percent <= percentage < band.maximum_percent:
            return band.grade
        if percentage == Decimal("100.00") and band.maximum_percent == Decimal("100.00"):
            return band.grade
    return ""


class AcademicPeriodAPIView(APIView):
    permission_classes = [IsAuthenticated, HasSchoolMembershipAndRole]
    read_roles = {SchoolMembership.Role.OWNER, SchoolMembership.Role.ADMIN, SchoolMembership.Role.PRINCIPAL, SchoolMembership.Role.TEACHER}
    write_roles = {SchoolMembership.Role.OWNER, SchoolMembership.Role.ADMIN, SchoolMembership.Role.PRINCIPAL}

    def get(self, request):
        school_id = request.headers.get("X-School-ID")
        rows = AcademicPeriod.objects.filter(
            school_id=school_id, academic_year__school_id=school_id
        ).select_related("academic_year")
        return Response([{
            "id": str(row.pk), "name": row.name,
            "academic_year": str(row.academic_year_id),
            "academic_year_name": row.academic_year.name,
            "starts_on": row.starts_on.isoformat(),
            "ends_on": row.ends_on.isoformat(),
            "is_current": row.is_current,
        } for row in rows])

    @transaction.atomic
    def post(self, request):
        school_id = request.headers.get("X-School-ID")
        name = str(request.data.get("name", "")).strip()
        year_id = str(request.data.get("academic_year", "")).strip()
        starts_on = parse_date(str(request.data.get("starts_on", "")))
        ends_on = parse_date(str(request.data.get("ends_on", "")))
        is_current = request.data.get("is_current", False) is True
        if not name or len(name) > 80 or not starts_on or not ends_on or ends_on <= starts_on:
            return Response({"detail": "Provide a name and a valid period date range."}, status=400)
        year = AcademicYear.objects.filter(pk=year_id, school_id=school_id).first()
        if year is None:
            return Response({"detail": "Select an academic year belonging to this school."}, status=400)
        if starts_on < year.starts_on or ends_on > year.ends_on:
            return Response({"detail": "The period must fall within its academic year."}, status=400)
        if AcademicPeriod.objects.filter(school_id=school_id, academic_year=year, name__iexact=name).exists():
            return Response({"detail": "A period with this name already exists in the academic year."}, status=409)
        if AcademicPeriod.objects.filter(
            school_id=school_id, academic_year=year,
            starts_on__lte=ends_on, ends_on__gte=starts_on,
        ).exists():
            return Response({"detail": "Reporting periods in the same academic year cannot overlap."}, status=409)
        if is_current:
            AcademicPeriod.objects.filter(school_id=school_id, academic_year=year, is_current=True).update(is_current=False)
        period = AcademicPeriod.objects.create(
            school_id=school_id, academic_year=year, name=name,
            starts_on=starts_on, ends_on=ends_on, is_current=is_current,
        )
        AuditEvent.objects.create(
            school_id=school_id, actor=request.user, action="academic_period_created",
            object_type="AcademicPeriod", object_id=str(period.pk),
        )
        return Response({
            "id": str(period.pk), "name": period.name,
            "academic_year": str(year.pk), "academic_year_name": year.name,
            "starts_on": period.starts_on.isoformat(), "ends_on": period.ends_on.isoformat(),
            "is_current": period.is_current,
        }, status=201)


class GradingScaleAPIView(APIView):
    permission_classes = [IsAuthenticated, HasSchoolMembershipAndRole]
    read_roles = {SchoolMembership.Role.OWNER, SchoolMembership.Role.ADMIN, SchoolMembership.Role.TEACHER}
    write_roles = {SchoolMembership.Role.OWNER, SchoolMembership.Role.ADMIN}

    def get(self, request):
        school_id = request.headers.get("X-School-ID")
        scales = GradingScale.objects.filter(school_id=school_id).prefetch_related("bands")
        return Response([{
            "id": str(scale.pk), "name": scale.name, "is_default": scale.is_default,
            "bands": [{
                "grade": band.grade, "descriptor": band.descriptor,
                "minimum_percent": str(band.minimum_percent),
                "maximum_percent": str(band.maximum_percent),
                "grade_point": str(band.grade_point) if band.grade_point is not None else None,
            } for band in scale.bands.all()],
        } for scale in scales])

    @transaction.atomic
    def post(self, request):
        school_id = request.headers.get("X-School-ID")
        name = str(request.data.get("name", "")).strip()
        raw_bands = request.data.get("bands")
        is_default = request.data.get("is_default", False) is True
        if not name or len(name) > 100 or not isinstance(raw_bands, list) or not 2 <= len(raw_bands) <= 12:
            return Response({"detail": "Provide a scale name and between 2 and 12 grade bands."}, status=400)
        parsed = []
        grades = set()
        try:
            for item in raw_bands:
                if not isinstance(item, dict):
                    raise ValueError("Each grading band must be an object.")
                grade = str(item.get("grade", "")).strip()
                lower = Decimal(str(item.get("minimum_percent", "")))
                upper = Decimal(str(item.get("maximum_percent", "")))
                point_raw = item.get("grade_point")
                point = Decimal(str(point_raw)) if point_raw not in (None, "") else None
                if (
                    not grade or len(grade) > 12 or grade.casefold() in grades
                    or not lower.is_finite() or not upper.is_finite()
                    or lower < 0 or upper > 100 or upper <= lower
                    or lower != lower.quantize(Decimal("0.01"))
                    or upper != upper.quantize(Decimal("0.01"))
                    or (point is not None and (not point.is_finite() or point < 0 or point > 5 or point != point.quantize(Decimal("0.01"))))
                ):
                    raise ValueError("Each band needs a unique grade, valid 0–100 boundaries and an optional grade point from 0 to 5.")
                grades.add(grade.casefold())
                parsed.append({
                    "grade": grade, "descriptor": str(item.get("descriptor", ""))[:100],
                    "minimum_percent": lower, "maximum_percent": upper, "grade_point": point,
                })
        except (InvalidOperation, TypeError, ValueError) as exc:
            return Response({"detail": str(exc) or "Invalid grading band."}, status=400)
        parsed.sort(key=lambda item: item["minimum_percent"])
        if parsed[0]["minimum_percent"] != Decimal("0.00") or parsed[-1]["maximum_percent"] != Decimal("100.00"):
            return Response({"detail": "Grade bands must cover the complete 0–100% range."}, status=400)
        for index in range(1, len(parsed)):
            if parsed[index - 1]["maximum_percent"] != parsed[index]["minimum_percent"]:
                return Response({"detail": "Grade bands must be contiguous with no gaps or overlaps."}, status=400)
        if GradingScale.objects.filter(school_id=school_id, name__iexact=name).exists():
            return Response({"detail": "A grading scale with this name already exists."}, status=409)
        if is_default:
            GradingScale.objects.filter(school_id=school_id, is_default=True).update(is_default=False)
        scale = GradingScale.objects.create(
            school_id=school_id, name=name, is_default=is_default, created_by=request.user,
        )
        GradingBand.objects.bulk_create([
            GradingBand(school_id=school_id, grading_scale=scale, **item)
            for item in parsed
        ])
        AuditEvent.objects.create(
            school_id=school_id, actor=request.user, action="grading_scale_created",
            object_type="GradingScale", object_id=str(scale.pk),
            details={"band_count": len(parsed), "is_default": is_default},
        )
        return Response({"id": str(scale.pk), "name": scale.name, "is_default": scale.is_default, "bands": len(parsed)}, status=201)


class OfficialReportCardAPIView(APIView):
    permission_classes = [IsAuthenticated, HasSchoolMembershipAndRole]
    read_roles = {
        SchoolMembership.Role.OWNER, SchoolMembership.Role.ADMIN, SchoolMembership.Role.PRINCIPAL,
        SchoolMembership.Role.TEACHER, SchoolMembership.Role.GUARDIAN,
    }
    write_roles = {SchoolMembership.Role.OWNER, SchoolMembership.Role.ADMIN, SchoolMembership.Role.PRINCIPAL}

    def _card_payload(self, card, user=None, role=None):
        return {
            "id": str(card.pk),
            "status": card.status,
            "can_approve": bool(user and role in {SchoolMembership.Role.OWNER, SchoolMembership.Role.ADMIN, SchoolMembership.Role.PRINCIPAL} and card.status == ReportCard.Status.SUBMITTED and card.submitted_by_id != user.pk),
            "student": {
                "id": str(card.student_id),
                "name": f"{card.student.first_name} {card.student.last_name}".strip(),
                "admission_number": card.student.admission_number,
                "grade": card.student.grade, "section": card.student.section,
            },
            "school_class": card.school_class.name,
            "academic_period": {"id": str(card.academic_period_id), "name": card.academic_period.name},
            "academic_year": card.academic_period.academic_year.name,
            "grading_scale": card.grading_scale.name,
            "overall_percentage": str(card.overall_percentage) if card.overall_percentage is not None else None,
            "overall_grade": card.overall_grade,
            "teacher_comment": card.teacher_comment,
            "principal_comment": card.principal_comment,
            "subjects": [{
                "id": str(row.pk), "class_subject": str(row.class_subject_id),
                "subject": row.subject_name,
                "percentage": str(row.percentage) if row.percentage is not None else None,
                "grade": row.grade_label, "assessments_recorded": row.assessments_recorded,
                "teacher_comment": row.teacher_comment,
            } for row in card.subjects.all()],
            "created_at": card.created_at.isoformat(),
            "submitted_at": card.submitted_at.isoformat() if card.submitted_at else None,
            "approved_at": card.approved_at.isoformat() if card.approved_at else None,
            "published_at": card.published_at.isoformat() if card.published_at else None,
        }

    def get(self, request):
        school_id = request.headers.get("X-School-ID")
        membership = SchoolMembership.objects.filter(
            user=request.user, school_id=school_id, is_active=True, school__is_active=True,
        ).first()
        if membership is None:
            return Response({"detail": "Active school membership required."}, status=403)
        cards = ReportCard.objects.filter(
            school_id=school_id, student__school_id=school_id,
            school_class__school_id=school_id, academic_period__school_id=school_id,
            grading_scale__school_id=school_id,
        ).select_related(
            "student", "school_class", "academic_period__academic_year", "grading_scale",
        ).prefetch_related("subjects")
        period_id = request.query_params.get("academic_period")
        if period_id:
            cards = cards.filter(academic_period_id=period_id)
        if membership.role == SchoolMembership.Role.TEACHER:
            cards = cards.filter(school_class__class_subjects__teacher=request.user).distinct()
        elif membership.role == SchoolMembership.Role.GUARDIAN:
            linked_students = StudentGuardian.objects.filter(
                school_id=school_id, guardian__school_id=school_id,
                guardian__user=request.user, receives_academic_updates=True,
                student__school_id=school_id,
            ).values_list("student_id", flat=True)
            cards = cards.filter(student_id__in=linked_students, status=ReportCard.Status.PUBLISHED)
        return Response({"cards": [self._card_payload(card, request.user, membership.role) for card in cards]})

    @transaction.atomic
    def post(self, request):
        school_id = request.headers.get("X-School-ID")
        class_id = str(request.data.get("school_class", "")).strip()
        period_id = str(request.data.get("academic_period", "")).strip()
        scale_id = str(request.data.get("grading_scale", "")).strip()
        school_class = SchoolClass.objects.filter(
            pk=class_id, school_id=school_id, academic_year__school_id=school_id,
        ).select_related("academic_year").first()
        period = AcademicPeriod.objects.filter(
            pk=period_id, school_id=school_id, academic_year__school_id=school_id,
        ).select_related("academic_year").first()
        scale = GradingScale.objects.filter(school_id=school_id, pk=scale_id).prefetch_related("bands").first()
        if not school_class or not period or period.academic_year_id != school_class.academic_year_id or not scale:
            return Response({"detail": "Select a class, academic period and grading scale belonging to the same school and academic year."}, status=400)
        bands = sorted(scale.bands.all(), key=lambda band: band.minimum_percent)
        if not bands or bands[0].minimum_percent != Decimal("0.00") or bands[-1].maximum_percent != Decimal("100.00"):
            return Response({"detail": "The selected grading scale is incomplete."}, status=400)
        if any(
            bands[index - 1].maximum_percent != bands[index].minimum_percent
            for index in range(1, len(bands))
        ):
            return Response({"detail": "The selected grading scale contains gaps or overlapping bands."}, status=400)
        assignments = list(ClassSubject.objects.filter(
            school_id=school_id, school_class=school_class, subject__school_id=school_id,
        ).select_related("subject"))
        if not assignments:
            return Response({"detail": "Add class subjects before generating report cards."}, status=400)
        active_enrolments = ClassEnrollment.objects.filter(
            school_id=school_id, school_class=school_class, is_active=True,
            student__school_id=school_id, student__status=Student.Status.ACTIVE,
        )
        if active_enrolments.exists():
            roster = list(Student.objects.filter(
                pk__in=active_enrolments.values_list("student_id", flat=True),
                school_id=school_id, status=Student.Status.ACTIVE,
            ).order_by("last_name", "first_name"))
        else:
            grade_level = str(school_class.grade_level).replace("Grade", "").strip().casefold()
            section = str(school_class.section).strip().casefold()
            roster = [
                student for student in Student.objects.filter(school_id=school_id, status=Student.Status.ACTIVE)
                if str(student.grade).replace("Grade", "").strip().casefold() == grade_level
                and (not section or str(student.section).strip().casefold() == section)
            ]
        if not roster:
            return Response({"detail": "There are no active students in this class roster."}, status=400)

        existing_student_ids = set(
            ReportCard.objects.filter(
                school_id=school_id, academic_period=period,
                student_id__in=[student.pk for student in roster],
            ).values_list("student_id", flat=True)
        )
        new_students = [student for student in roster if student.pk not in existing_student_ids]
        existing = len(existing_student_ids)
        cards = [
            ReportCard(
                school_id=school_id, student=student, school_class=school_class,
                academic_period=period, grading_scale=scale, created_by=request.user,
            )
            for student in new_students
        ]
        ReportCard.objects.bulk_create(cards)

        grade_entries = GradeEntry.objects.filter(
            school_id=school_id,
            student_id__in=[student.pk for student in new_students],
            assessment__school_id=school_id,
            assessment__class_subject_id__in=[assignment.pk for assignment in assignments],
            assessment__assessment_date__gte=period.starts_on,
            assessment__assessment_date__lte=period.ends_on,
        ).select_related("assessment")
        entries_by_subject = {}
        for entry in grade_entries:
            key = (entry.student_id, entry.assessment.class_subject_id)
            entries_by_subject.setdefault(key, []).append(entry)

        subject_rows = []
        for card in cards:
            subject_percentages = []
            for assignment in assignments:
                entries = entries_by_subject.get((card.student_id, assignment.pk), [])
                weighted_points = Decimal("0")
                total_weight = Decimal("0")
                for entry in entries:
                    weight = entry.assessment.weight_percent
                    maximum = entry.assessment.maximum_score
                    if weight > 0 and maximum > 0:
                        weighted_points += (entry.score / maximum * Decimal("100")) * weight
                        total_weight += weight
                percentage = (
                    (weighted_points / total_weight).quantize(Decimal("0.01"))
                    if total_weight else None
                )
                subject_rows.append(ReportCardSubject(
                    school_id=school_id, report_card=card, class_subject=assignment,
                    subject_name=assignment.subject.name, percentage=percentage,
                    grade_label=_grade_for_percentage(scale, percentage),
                    assessments_recorded=len(entries),
                ))
                if percentage is not None:
                    subject_percentages.append(percentage)
            overall = (
                (sum(subject_percentages, Decimal("0")) / len(subject_percentages)).quantize(Decimal("0.01"))
                if subject_percentages else None
            )
            card.overall_percentage = overall
            card.overall_grade = _grade_for_percentage(scale, overall)
        if subject_rows:
            ReportCardSubject.objects.bulk_create(subject_rows)
        if cards:
            ReportCard.objects.bulk_update(cards, ["overall_percentage", "overall_grade", "updated_at"])
        created = len(cards)

        AuditEvent.objects.create(
            school_id=school_id, actor=request.user, action="report_cards_generated",
            object_type="AcademicPeriod", object_id=str(period.pk),
            details={"class_id": str(school_class.pk), "created_count": created, "existing_count": existing},
        )
        return Response({"created_count": created, "existing_count": existing, "total_students": len(roster)}, status=201)


class OfficialReportCardTransitionAPIView(APIView):
    permission_classes = [IsAuthenticated, HasSchoolMembershipAndRole]
    write_roles = {SchoolMembership.Role.OWNER, SchoolMembership.Role.ADMIN, SchoolMembership.Role.PRINCIPAL}

    @transaction.atomic
    def post(self, request, report_card_id):
        school_id = request.headers.get("X-School-ID")
        card = ReportCard.objects.select_for_update().filter(
            pk=report_card_id, school_id=school_id,
            student__school_id=school_id, school_class__school_id=school_id,
            academic_period__school_id=school_id, grading_scale__school_id=school_id,
        ).first()
        if card is None:
            return Response({"detail": "Report card not found."}, status=404)
        action = str(request.data.get("action", "")).strip()
        now = timezone.now()
        if action == "submit":
            if card.status != ReportCard.Status.DRAFT:
                return Response({"detail": "Only draft report cards can be submitted."}, status=409)
            if card.subjects.filter(models.Q(assessments_recorded=0) | models.Q(percentage__isnull=True)).exists() or not card.subjects.exists():
                return Response({"detail": "Complete every class subject gradebook before submitting this report card."}, status=400)
            card.status = ReportCard.Status.SUBMITTED
            card.submitted_by = request.user
            card.submitted_at = now
        elif action == "approve":
            if card.status != ReportCard.Status.SUBMITTED:
                return Response({"detail": "Only submitted report cards can be approved."}, status=409)
            if card.submitted_by_id == request.user.pk:
                return Response({"detail": "A different school administrator must approve the submitted report card."}, status=403)
            comment = str(request.data.get("principal_comment", "") or "")
            if len(comment) > 3000:
                return Response({"detail": "The principal comment must be 3,000 characters or fewer."}, status=400)
            card.status = ReportCard.Status.APPROVED
            card.approved_by = request.user
            card.approved_at = now
            card.principal_comment = comment
        elif action == "publish":
            if card.status != ReportCard.Status.APPROVED:
                return Response({"detail": "Only approved report cards can be published."}, status=409)
            card.status = ReportCard.Status.PUBLISHED
            card.published_by = request.user
            card.published_at = now
        else:
            return Response({"detail": "Action must be submit, approve or publish."}, status=400)
        card.save()
        AuditEvent.objects.create(
            school_id=school_id, actor=request.user, action=f"report_card_{action}",
            object_type="ReportCard", object_id=str(card.pk),
            details={"student_id": str(card.student_id), "period_id": str(card.academic_period_id)},
        )
        return Response({"id": str(card.pk), "status": card.status})


class ReportCardSubjectCommentAPIView(APIView):
    permission_classes = [IsAuthenticated, HasSchoolMembershipAndRole]
    write_roles = {
        SchoolMembership.Role.OWNER, SchoolMembership.Role.ADMIN,
        SchoolMembership.Role.TEACHER,
    }

    def patch(self, request, report_card_id, subject_row_id):
        school_id = request.headers.get("X-School-ID")
        card = ReportCard.objects.filter(
            pk=report_card_id, school_id=school_id,
            student__school_id=school_id, school_class__school_id=school_id,
            academic_period__school_id=school_id, grading_scale__school_id=school_id,
        ).first()
        row = ReportCardSubject.objects.filter(
            pk=subject_row_id, report_card=card, school_id=school_id,
            class_subject__school_id=school_id,
            class_subject__school_class=card.school_class if card else None,
        ).select_related("class_subject").first() if card else None
        if row is None:
            return Response({"detail": "Report card subject not found."}, status=404)
        if card.status != ReportCard.Status.DRAFT:
            return Response({"detail": "Subject comments are locked after the report card is submitted."}, status=409)
        comment = str(request.data.get("teacher_comment", "") or "")
        if len(comment) > 500:
            return Response({"detail": "Subject feedback must be 500 characters or fewer."}, status=400)
        role = SchoolMembership.objects.filter(
            user=request.user, school_id=school_id, is_active=True,
        ).values_list("role", flat=True).first()
        if role == SchoolMembership.Role.TEACHER and row.class_subject.teacher_id != request.user.pk:
            return Response({"detail": "Teachers can comment only on their assigned subjects."}, status=403)
        row.teacher_comment = comment
        row.save(update_fields=["teacher_comment", "updated_at"])
        AuditEvent.objects.create(
            school_id=school_id, actor=request.user, action="report_card_subject_commented",
            object_type="ReportCardSubject", object_id=str(row.pk),
        )
        return Response({"id": str(row.pk), "teacher_comment": row.teacher_comment})


class FeeInvoiceViewSet(SchoolScopedViewSet):
    read_roles = {SchoolMembership.Role.OWNER, SchoolMembership.Role.ADMIN, SchoolMembership.Role.PRINCIPAL}
    queryset = FeeInvoice.objects.select_related("student").all()
    serializer_class = FeeInvoiceSerializer


class FeePaymentViewSet(SchoolScopedViewSet):
    read_roles = {SchoolMembership.Role.OWNER, SchoolMembership.Role.ADMIN, SchoolMembership.Role.PRINCIPAL}
    queryset = FeePayment.objects.select_related("invoice").all()
    serializer_class = FeePaymentSerializer

    @transaction.atomic
    def perform_create(self, serializer):
        invoice = FeeInvoice.objects.select_for_update().get(
            pk=serializer.validated_data["invoice"].pk,
            school_id=self.request.headers.get("X-School-ID"),
        )
        if invoice.status == FeeInvoice.Status.VOID:
            raise DRFValidationError({"invoice": "Payments cannot be recorded against a void invoice."})
        received_before = FeePayment.objects.filter(invoice=invoice).aggregate(total=models.Sum("amount"))["total"] or Decimal("0")
        if received_before + serializer.validated_data["amount"] > invoice.amount_due:
            raise DRFValidationError({"amount": "The payment exceeds the invoice's remaining balance."})
        payment = serializer.save(school=invoice.school)
        received = received_before + payment.amount
        invoice.status = FeeInvoice.Status.PAID if received >= invoice.amount_due else FeeInvoice.Status.PART_PAID
        invoice.save(update_fields=["status", "updated_at"])
        AuditEvent.objects.create(
            school=invoice.school, actor=self.request.user, action="fee_payment_recorded",
            object_type="FeePayment", object_id=str(payment.pk),
            details={"invoice_id": str(invoice.pk), "amount": str(payment.amount), "status": invoice.status},
        )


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
    read_roles = {SchoolMembership.Role.OWNER, SchoolMembership.Role.ADMIN, SchoolMembership.Role.PRINCIPAL}

    def get_queryset(self):
        school_id = self.request.headers.get("X-School-ID")
        if not school_id:
            return AuditEvent.objects.none()
        return AuditEvent.objects.filter(school_id=school_id)


class OperationalRecordViewSet(SchoolScopedViewSet):
    """Role-restricted, school-scoped CRUD for campus service records."""
    queryset = OperationalRecord.objects.all()
    serializer_class = OperationalRecordSerializer
    read_roles = {SchoolMembership.Role.OWNER, SchoolMembership.Role.ADMIN, SchoolMembership.Role.PRINCIPAL}
    write_roles = {SchoolMembership.Role.OWNER, SchoolMembership.Role.ADMIN, SchoolMembership.Role.PRINCIPAL}

    def get_queryset(self):
        queryset = super().get_queryset()
        module = self.request.query_params.get("module")
        record_type = self.request.query_params.get("record_type")
        if module:
            queryset = queryset.filter(module=module)
        if record_type:
            queryset = queryset.filter(record_type=record_type)
        return queryset

    def perform_create(self, serializer):
        school = self.get_school()
        instance = serializer.save(school=school, created_by=self.request.user)
        AuditEvent.objects.create(
            school=school, actor=self.request.user, action="created",
            object_type="OperationalRecord", object_id=str(instance.pk),
            details={"module": instance.module, "record_type": instance.record_type, "reference": instance.reference},
        )

    def perform_update(self, serializer):
        instance = serializer.save()
        AuditEvent.objects.create(
            school=instance.school, actor=self.request.user, action="updated",
            object_type="OperationalRecord", object_id=str(instance.pk),
            details={"module": instance.module, "record_type": instance.record_type, "reference": instance.reference},
        )

    def destroy(self, request, *args, **kwargs):
        instance = self.get_object()
        instance.status = "archived"
        instance.save(update_fields=["status", "updated_at"])
        AuditEvent.objects.create(
            school=instance.school, actor=request.user, action="archived",
            object_type="OperationalRecord", object_id=str(instance.pk),
            details={"module": instance.module, "reference": instance.reference},
        )
        return Response(status=status.HTTP_204_NO_CONTENT)
