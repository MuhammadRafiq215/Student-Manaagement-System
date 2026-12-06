from rest_framework import serializers
from django.utils import timezone
from django.db import models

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
    StudentGuardian, Subject, TimetableSlot, SchoolAnnouncement,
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
class FeePaymentSerializer(SchoolOwnedSerializer):
    class Meta:
        model = FeePayment
        fields = "__all__"
        read_only_fields = ("id", "school", "created_at", "updated_at")

    def validate(self, attrs):
        attrs = super().validate(attrs)
        from django.db.models import Sum
        from decimal import Decimal

        invoice = attrs.get("invoice", self.instance.invoice if self.instance else None)
        amount = attrs.get("amount", self.instance.amount if self.instance else Decimal("0"))
        if amount <= 0:
            raise serializers.ValidationError({"amount": "A payment must be greater than zero."})
        if invoice is not None:
            if invoice.status == "void":
                raise serializers.ValidationError({"invoice": "Payments cannot be recorded against a void invoice."})
            existing = FeePayment.objects.filter(invoice=invoice)
            if self.instance:
                existing = existing.exclude(pk=self.instance.pk)
            received = existing.aggregate(total=Sum("amount"))["total"] or Decimal("0")
            if received + amount > invoice.amount_due:
                raise serializers.ValidationError({"amount": "The payment exceeds the invoice's remaining balance."})
        return attrs
GradeEntrySerializer = school_serializer(GradeEntry)
class GuardianSerializer(SchoolOwnedSerializer):
    class Meta:
        model = Guardian
        fields = "__all__"
        read_only_fields = ("id", "school", "created_at", "updated_at", "user")
SchoolClassSerializer = school_serializer(SchoolClass)
SchoolNotificationSerializer = school_serializer(SchoolNotification)
StaffProfileSerializer = school_serializer(StaffProfile)
StudentGuardianSerializer = school_serializer(StudentGuardian)
SubjectSerializer = school_serializer(Subject)
TimetableSlotSerializer = school_serializer(TimetableSlot)


class SchoolAnnouncementSerializer(serializers.ModelSerializer):
    message = serializers.CharField(max_length=10000)

    class Meta:
        model = SchoolAnnouncement
        fields = [
            "id", "school", "title", "message", "category", "audience", "status",
            "published_at", "expires_at", "created_by", "published_by",
            "created_at", "updated_at",
        ]
        read_only_fields = [
            "id", "school", "published_at", "created_by", "published_by",
            "created_at", "updated_at",
        ]

    def validate(self, attrs):
        attrs = super().validate(attrs)
        expires_at = attrs.get("expires_at", self.instance.expires_at if self.instance else None)
        published_at = attrs.get("published_at", self.instance.published_at if self.instance else None)
        status_value = attrs.get("status", self.instance.status if self.instance else "draft")
        if expires_at and status_value == "published" and expires_at <= timezone.now():
            raise serializers.ValidationError({"expires_at": "A published announcement must expire in the future."})
        if expires_at and published_at and expires_at <= published_at:
            raise serializers.ValidationError({"expires_at": "Expiry must be later than publication."})
        return attrs
