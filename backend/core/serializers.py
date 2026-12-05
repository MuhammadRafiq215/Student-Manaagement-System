from rest_framework import serializers\nfrom django.db import models

from .models import Student


class StudentSerializer(serializers.ModelSerializer):
    school = serializers.UUIDField(source="school_id", read_only=True)

    class Meta:
        model = Student
        fields = [
            "id", "school", "admission_number", "first_name", "last_name",
            "email", "grade", "section", "status", "joined_on", "created_at", "updated_at",
        ]
        read_only_fields = ["id", "school", "created_at", "updated_at"]


from .models import (
    AcademicYear, AdmissionApplication, Assessment, AttendanceRecord,
    AuditEvent, ClassEnrollment, ClassSubject, FeeInvoice, FeePayment,
    GradeEntry, Guardian, SchoolClass, SchoolNotification, StaffProfile,
    StudentGuardian, Subject, TimetableSlot,
)


class SchoolOwnedSerializer(serializers.ModelSerializer):
    """Prevent relationships from crossing school boundaries."""
    def validate(self, attrs):
        attrs = super().validate(attrs)
        school_id = self.context.get("school_id")
        for field_name, value in attrs.items():
            if isinstance(value, models.Model):
                related_school_id = getattr(value, "school_id", None)
                if related_school_id and str(related_school_id) != str(school_id):
                    raise serializers.ValidationError("Related records must belong to the active school.")
                if field_name in {"user", "teacher", "recipient", "marked_by"} and value is not None:
                    from .models import SchoolMembership
                    if not SchoolMembership.objects.filter(
                        user=value, school_id=school_id, is_active=True, school__is_active=True
                    ).exists():
                        raise serializers.ValidationError(
                            {field_name: "This account must have an active membership in the selected school."}
                        )
        return attrs

    class Meta:
        fields = "__all__"
        read_only_fields = ("id", "school", "created_at", "updated_at")


def school_serializer(model):
    meta = type("Meta", (), {
        "model": model,
        "fields": "__all__",
        "read_only_fields": ("id", "school", "created_at", "updated_at"),
    })
    return type(f"{model.__name__}Serializer", (SchoolOwnedSerializer,), {"Meta": meta})


AcademicYearSerializer = school_serializer(AcademicYear)
AdmissionApplicationSerializer = school_serializer(AdmissionApplication)
AssessmentSerializer = school_serializer(Assessment)
AttendanceRecordSerializer = school_serializer(AttendanceRecord)
AuditEventSerializer = school_serializer(AuditEvent)
ClassEnrollmentSerializer = school_serializer(ClassEnrollment)
ClassSubjectSerializer = school_serializer(ClassSubject)
FeeInvoiceSerializer = school_serializer(FeeInvoice)
FeePaymentSerializer = school_serializer(FeePayment)
GradeEntrySerializer = school_serializer(GradeEntry)
GuardianSerializer = school_serializer(Guardian)
SchoolClassSerializer = school_serializer(SchoolClass)
SchoolNotificationSerializer = school_serializer(SchoolNotification)
StaffProfileSerializer = school_serializer(StaffProfile)
StudentGuardianSerializer = school_serializer(StudentGuardian)
SubjectSerializer = school_serializer(Subject)
TimetableSlotSerializer = school_serializer(TimetableSlot)
