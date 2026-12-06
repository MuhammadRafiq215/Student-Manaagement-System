from uuid import uuid4

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils.text import slugify
from rest_framework import status, viewsets
from django.db import models
from rest_framework.authtoken.models import Token
from rest_framework.exceptions import MethodNotAllowed, PermissionDenied
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from .models import School, SchoolMembership, Student
from .permissions import HasSchoolMembershipAndRole
from .serializers import StudentSerializer


class HealthAPIView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def get(self, request):
        return Response({"status": "ok", "service": "northstar-api"})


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
    StudentGuardian, Subject, TimetableSlot,
)
from .serializers import (
    AcademicYearSerializer, AdmissionApplicationSerializer, AssessmentSerializer,
    AttendanceRecordSerializer, AuditEventSerializer, ClassEnrollmentSerializer,
    ClassSubjectSerializer, FeeInvoiceSerializer, FeePaymentSerializer,
    GradeEntrySerializer, GuardianSerializer, SchoolClassSerializer,
    SchoolNotificationSerializer, StaffProfileSerializer, StudentGuardianSerializer,
    SubjectSerializer, TimetableSlotSerializer,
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
        if self.request.user.school_memberships.filter(
            school=school, is_active=True, role=SchoolMembership.Role.TEACHER
        ).exists():
            self.validate_teacher_create(serializer)
        instance = serializer.save(school=school)
        AuditEvent.objects.create(
            school=school, actor=self.request.user, action="created",
            object_type=instance.__class__.__name__, object_id=str(instance.pk),
        )

    def validate_teacher_create(self, serializer):
        raise PermissionDenied("Teachers may only create records for their assigned classes and subjects.")

    def perform_update(self, serializer):
        school = self.get_school()
        if self.request.user.school_memberships.filter(
            school=school, is_active=True, role=SchoolMembership.Role.TEACHER
        ).exists():
            self.validate_teacher_create(serializer)
        instance = serializer.save()
        AuditEvent.objects.create(
            school=instance.school, actor=self.request.user, action="updated",
            object_type=instance.__class__.__name__, object_id=str(instance.pk),
        )


class TeacherAssignmentScopedViewSet(SchoolScopedViewSet):
    """Limit teacher reads and writes to classes/subjects explicitly assigned to them."""
    teacher_lookup = None

    def get_queryset(self):
        queryset = super().get_queryset()
        is_teacher = SchoolMembership.objects.filter(
            user=self.request.user,
            school_id=self.request.headers.get("X-School-ID"),
            is_active=True,
            role=SchoolMembership.Role.TEACHER,
        ).exists()
        if is_teacher and self.teacher_lookup:
            return queryset.filter(**{self.teacher_lookup: self.request.user}).distinct()
        return queryset

    def validate_teacher_create(self, serializer):
        values = serializer.validated_data
        user = self.request.user
        if isinstance(self, AttendanceRecordViewSet):
            school_class = values.get(
                "school_class", serializer.instance.school_class if serializer.instance else None
            )
            student = values.get(
                "student", serializer.instance.student if serializer.instance else None
            )
            assigned = school_class and school_class.class_subjects.filter(teacher=user).exists()
            enrolled = school_class and student and school_class.enrollments.filter(
                student=student, is_active=True
            ).exists()
            if not (assigned and enrolled):
                raise PermissionDenied("Attendance can only be recorded for an enrolled student in a class assigned to you.")
        elif isinstance(self, AssessmentViewSet):
            class_subject = values.get(
                "class_subject", serializer.instance.class_subject if serializer.instance else None
            )
            if not class_subject or class_subject.teacher_id != user.id:
                raise PermissionDenied("Assessments can only be created for a subject assigned to you.")
        elif isinstance(self, GradeEntryViewSet):
            assessment = values.get(
                "assessment", serializer.instance.assessment if serializer.instance else None
            )
            student = values.get(
                "student", serializer.instance.student if serializer.instance else None
            )
            assigned = assessment and assessment.class_subject.teacher_id == user.id
            enrolled = assessment and student and assessment.class_subject.school_class.enrollments.filter(
                student=student, is_active=True
            ).exists()
            if not (assigned and enrolled):
                raise PermissionDenied("Grades can only be entered for enrolled students in your assigned class and subject.")
        else:
            raise PermissionDenied("This operation is not available to teachers.")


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


class SchoolClassViewSet(TeacherAssignmentScopedViewSet):
    queryset = SchoolClass.objects.select_related("academic_year").all()
    serializer_class = SchoolClassSerializer
    teacher_lookup = "class_subjects__teacher"


class SubjectViewSet(SchoolScopedViewSet):
    queryset = Subject.objects.all()
    serializer_class = SubjectSerializer


class ClassSubjectViewSet(TeacherAssignmentScopedViewSet):
    queryset = ClassSubject.objects.select_related("school_class", "subject").all()
    serializer_class = ClassSubjectSerializer
    teacher_lookup = "teacher"


class TimetableSlotViewSet(TeacherAssignmentScopedViewSet):
    queryset = TimetableSlot.objects.select_related("class_subject").all()
    serializer_class = TimetableSlotSerializer
    teacher_lookup = "class_subject__teacher"


class ClassEnrollmentViewSet(TeacherAssignmentScopedViewSet):
    queryset = ClassEnrollment.objects.select_related("student", "school_class").all()
    serializer_class = ClassEnrollmentSerializer
    teacher_lookup = "school_class__class_subjects__teacher"


class AttendanceRecordViewSet(TeacherAssignmentScopedViewSet):
    queryset = AttendanceRecord.objects.select_related("student", "school_class").all()
    serializer_class = AttendanceRecordSerializer
    write_roles = {SchoolMembership.Role.OWNER, SchoolMembership.Role.ADMIN, SchoolMembership.Role.TEACHER}
    teacher_lookup = "school_class__class_subjects__teacher"


class AssessmentViewSet(TeacherAssignmentScopedViewSet):
    queryset = Assessment.objects.select_related("class_subject").all()
    serializer_class = AssessmentSerializer
    write_roles = {SchoolMembership.Role.OWNER, SchoolMembership.Role.ADMIN, SchoolMembership.Role.TEACHER}
    teacher_lookup = "class_subject__teacher"


class GradeEntryViewSet(TeacherAssignmentScopedViewSet):
    queryset = GradeEntry.objects.select_related("assessment", "student").all()
    serializer_class = GradeEntrySerializer
    write_roles = {SchoolMembership.Role.OWNER, SchoolMembership.Role.ADMIN, SchoolMembership.Role.TEACHER}
    teacher_lookup = "assessment__class_subject__teacher"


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
