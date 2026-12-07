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
    AcademicYear, AdmissionApplication, Assessment, AttendanceRecord, Campus,
    AccountActionToken, AuditEvent, ClassEnrollment, ClassSubject, Department, FeeInvoice, FeePayment,
    GradeEntry, Guardian, SchoolClass, SchoolNotification, StaffProfile,
    StudentGuardian, Subject, TimetableSlot, SchoolAnnouncement, SchoolMembership, OperationalRecord,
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


class CampusSerializer(SchoolOwnedSerializer):
    class Meta:
        model = Campus
        fields = "__all__"
        read_only_fields = ("id", "school", "created_at", "updated_at")

    def validate(self, attrs):
        attrs = super().validate(attrs)
        school_id = self.context.get("school_id")
        code = attrs.get("code", self.instance.code if self.instance else "").strip().upper()
        is_main = attrs.get("is_main", self.instance.is_main if self.instance else False)
        duplicate_code = Campus.objects.filter(school_id=school_id, code__iexact=code)
        if self.instance:
            duplicate_code = duplicate_code.exclude(pk=self.instance.pk)
        if duplicate_code.exists():
            raise serializers.ValidationError({"code": "This campus code is already in use by this school."})
        if is_main:
            other_main = Campus.objects.filter(school_id=school_id, is_main=True)
            if self.instance:
                other_main = other_main.exclude(pk=self.instance.pk)
            if other_main.exists():
                raise serializers.ValidationError({"is_main": "This school already has a main campus. Update the existing main campus first."})
        attrs["code"] = code
        return attrs


class DepartmentSerializer(SchoolOwnedSerializer):
    class Meta:
        model = Department
        fields = "__all__"
        read_only_fields = ("id", "school", "created_at", "updated_at")

    def validate(self, attrs):
        attrs = super().validate(attrs)
        name = attrs.get("name", self.instance.name if self.instance else "").strip()
        code = attrs.get("code", self.instance.code if self.instance else "").strip().upper()
        school_id = self.context.get("school_id")
        duplicate_code = Department.objects.filter(school_id=school_id, code__iexact=code)
        duplicate_name = Department.objects.filter(school_id=school_id, name__iexact=name)
        if self.instance:
            duplicate_code = duplicate_code.exclude(pk=self.instance.pk)
            duplicate_name = duplicate_name.exclude(pk=self.instance.pk)
        if duplicate_code.exists():
            raise serializers.ValidationError({"code": "This department code is already in use by this school."})
        if duplicate_name.exists():
            raise serializers.ValidationError({"name": "This department name is already in use by this school."})
        attrs["name"] = name
        attrs["code"] = code
        return attrs


class StaffProfileSerializer(SchoolOwnedSerializer):
    invitation_status = serializers.SerializerMethodField()
    invitation_expires_at = serializers.SerializerMethodField()
    account_status = serializers.SerializerMethodField()
    profile_completion = serializers.SerializerMethodField()
    profile_status = serializers.SerializerMethodField()

    class Meta:
        model = StaffProfile
        fields = "__all__"
        read_only_fields = ("id", "school", "user", "created_at", "updated_at")

    def _latest_invitation(self, obj):
        invitations = list(obj.account_action_tokens.all())
        return invitations[0] if invitations else None

    def get_invitation_status(self, obj):
        if obj.user_id:
            return "Activated"
        invitation = self._latest_invitation(obj)
        if invitation is None:
            return "Not invited"
        if invitation.consumed_at:
            return "Used"
        if invitation.expires_at <= timezone.now():
            return "Expired"
        return "Pending"

    def get_invitation_expires_at(self, obj):
        invitation = self._latest_invitation(obj)
        return invitation.expires_at if invitation and not invitation.consumed_at else None

    def get_account_status(self, obj):
        return "Active" if obj.user_id and obj.user.is_active else "Not activated"

    def get_profile_completion(self, obj):
        fields = [obj.employee_number, obj.full_name, obj.email, obj.job_title, obj.department_record_id, obj.campus_id, obj.joined_on]
        return round(sum(bool(value) for value in fields) / len(fields) * 100)

    def get_profile_status(self, obj):
        return "Complete" if self.get_profile_completion(obj) == 100 else "Needs completion"

    def validate(self, attrs):
        attrs = super().validate(attrs)
        campus = attrs.get("campus", self.instance.campus if self.instance else None)
        if campus is not None and not campus.is_active:
            raise serializers.ValidationError({"campus": "Choose an active campus."})
        department = attrs.get("department_record", self.instance.department_record if self.instance else None)
        if department is not None and not department.is_active:
            raise serializers.ValidationError({"department_record": "Choose an active department."})
        return attrs


AcademicYearSerializer = school_serializer(AcademicYear)


class AdmissionApplicationSerializer(SchoolOwnedSerializer):
    class Meta:
        model = AdmissionApplication
        fields = "__all__"
        read_only_fields = ("id", "school", "created_at", "updated_at", "student", "submitted_at")

    def validate(self, attrs):
        attrs = super().validate(attrs)
        if self.instance and "status" in attrs:
            current = self.instance.status
            requested = attrs["status"]
            transitions = {
                "draft": {"submitted", "withdrawn"},
                "submitted": {"under_review", "withdrawn"},
                "under_review": {"offered", "rejected", "withdrawn"},
                "offered": {"accepted", "rejected", "withdrawn"},
                "accepted": set(),
                "enrolled": set(),
                "rejected": set(),
                "withdrawn": set(),
            }
            if requested != current and requested not in transitions.get(current, set()):
                raise serializers.ValidationError({"status": f"Cannot move an application from {current} to {requested}."})
        return attrs
class AssessmentSerializer(SchoolOwnedSerializer):
    class Meta:
        model = Assessment
        fields = "__all__"
        read_only_fields = ("id", "school", "created_at", "updated_at")

    def validate(self, attrs):
        attrs = super().validate(attrs)
        maximum = attrs.get("maximum_score", self.instance.maximum_score if self.instance else None)
        weight = attrs.get("weight_percent", self.instance.weight_percent if self.instance else None)
        class_subject = attrs.get("class_subject", self.instance.class_subject if self.instance else None)
        assessment_date = attrs.get("assessment_date", self.instance.assessment_date if self.instance else None)
        if maximum is None or maximum <= 0:
            raise serializers.ValidationError({"maximum_score": "Maximum score must be greater than zero."})
        if weight is None or weight < 0 or weight > 100:
            raise serializers.ValidationError({"weight_percent": "Assessment weight must be between 0 and 100."})
        if class_subject and assessment_date:
            academic_year = class_subject.school_class.academic_year
            if not academic_year.starts_on <= assessment_date <= academic_year.ends_on:
                raise serializers.ValidationError({"assessment_date": "Assessment date must fall within the class academic year."})
            request = self.context.get("request")
            if request and request.user.is_authenticated:
                role = SchoolMembership.objects.filter(
                    user=request.user, school_id=self.context.get("school_id"),
                    is_active=True,
                ).values_list("role", flat=True).first()
                if role == SchoolMembership.Role.TEACHER and class_subject.teacher_id != request.user.pk:
                    raise serializers.ValidationError({"class_subject": "Teachers can create assessments only for their assigned class subjects."})
        return attrs


AttendanceRecordSerializer = school_serializer(AttendanceRecord)
AuditEventSerializer = school_serializer(AuditEvent)
ClassEnrollmentSerializer = school_serializer(ClassEnrollment)
ClassSubjectSerializer = school_serializer(ClassSubject)
class FeeInvoiceSerializer(SchoolOwnedSerializer):
    class Meta:
        model = FeeInvoice
        fields = "__all__"
        read_only_fields = ("id", "school", "created_at", "updated_at")

    def validate(self, attrs):
        attrs = super().validate(attrs)
        from decimal import Decimal
        from django.db.models import Sum
        invoice = self.instance
        amount_due = attrs.get("amount_due", invoice.amount_due if invoice else Decimal("0"))
        status_value = attrs.get("status", invoice.status if invoice else FeeInvoice.Status.DRAFT)
        if amount_due <= 0:
            raise serializers.ValidationError({"amount_due": "Invoice amount must be greater than zero."})
        if invoice is not None:
            received = FeePayment.objects.filter(invoice=invoice).aggregate(total=Sum("amount"))["total"] or Decimal("0")
            if amount_due < received:
                raise serializers.ValidationError({"amount_due": "The invoice amount cannot be reduced below payments already received."})
            if status_value == FeeInvoice.Status.VOID and received > 0:
                raise serializers.ValidationError({"status": "An invoice with recorded payments cannot be voided. Issue an adjustment instead."})
        return attrs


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
class GradeEntrySerializer(SchoolOwnedSerializer):
    class Meta:
        model = GradeEntry
        fields = "__all__"
        read_only_fields = ("id", "school", "created_at", "updated_at")

    def validate(self, attrs):
        attrs = super().validate(attrs)
        assessment = attrs.get("assessment", self.instance.assessment if self.instance else None)
        student = attrs.get("student", self.instance.student if self.instance else None)
        score = attrs.get("score", self.instance.score if self.instance else None)
        if assessment is None or student is None or score is None:
            raise serializers.ValidationError("Assessment, student and score are required.")
        if assessment.maximum_score <= 0 or score < 0 or score > assessment.maximum_score:
            raise serializers.ValidationError({
                "score": f"Score must be between 0 and {assessment.maximum_score}."
            })
        school_id = self.context.get("school_id")
        if str(assessment.school_id) != str(school_id) or str(student.school_id) != str(school_id):
            raise serializers.ValidationError("Assessment and student must belong to the active school.")
        request = self.context.get("request")
        if request and request.user.is_authenticated:
            role = SchoolMembership.objects.filter(
                user=request.user, school_id=school_id, is_active=True,
            ).values_list("role", flat=True).first()
            if role == SchoolMembership.Role.TEACHER and assessment.class_subject.teacher_id != request.user.pk:
                raise serializers.ValidationError({"assessment": "Teachers can enter marks only for their assigned class subjects."})
        school_class = assessment.class_subject.school_class
        active_roster = ClassEnrollment.objects.filter(
            school_id=school_id, school_class=school_class, is_active=True
        )
        if active_roster.exists():
            if not active_roster.filter(student=student).exists():
                raise serializers.ValidationError({"student": "Student is not actively enrolled in this class."})
        else:
            grade_level = str(school_class.grade_level).replace("Grade", "").strip().casefold()
            section = str(school_class.section).strip().casefold()
            if (
                str(student.grade).replace("Grade", "").strip().casefold() != grade_level
                or (section and str(student.section).strip().casefold() != section)
            ):
                raise serializers.ValidationError({"student": "Student does not match this class's grade and section."})
        return attrs


class GuardianSerializer(SchoolOwnedSerializer):
    student_id = serializers.UUIDField(write_only=True, required=False, allow_null=True)

    class Meta:
        model = Guardian
        fields = "__all__"
        read_only_fields = ("id", "school", "created_at", "updated_at", "user")

    def validate(self, attrs):
        attrs = super().validate(attrs)
        request = self.context.get("request")
        school_id = self.context.get("school_id")
        student_id = attrs.get("student_id")
        membership = SchoolMembership.objects.filter(
            user=getattr(request, "user", None),
            school_id=school_id,
            is_active=True,
            school__is_active=True,
        ).first()
        if membership and membership.role == SchoolMembership.Role.TEACHER and not self.instance and not student_id:
            raise serializers.ValidationError({
                "student_id": "Teachers must select a student they currently teach when adding a guardian."
            })
        if student_id:
            student = Student.objects.filter(pk=student_id, school_id=school_id).first()
            if student is None:
                raise serializers.ValidationError({"student_id": "Choose a student in the active school."})
            if membership and membership.role == SchoolMembership.Role.TEACHER:
                assigned = Student.objects.filter(
                    pk=student.pk,
                    status=Student.Status.ACTIVE,
                    class_enrollments__is_active=True,
                    class_enrollments__school_class__class_subjects__teacher=request.user,
                )
                if membership.campus_id:
                    assigned = assigned.filter(
                        class_enrollments__school_class__campus_id=membership.campus_id
                    )
                if not assigned.exists():
                    raise serializers.ValidationError({
                        "student_id": "You can only add guardians for students in your assigned teaching classes."
                    })
        return attrs

    def create(self, validated_data):
        student_id = validated_data.pop("student_id", None)
        from django.db import transaction
        with transaction.atomic():
            guardian = super().create(validated_data)
            if student_id:
                StudentGuardian.objects.create(
                    school=guardian.school,
                    student_id=student_id,
                    guardian=guardian,
                    is_primary=True,
                )
            return guardian

    def update(self, instance, validated_data):
        student_id = validated_data.pop("student_id", None)
        guardian = super().update(instance, validated_data)
        if student_id:
            StudentGuardian.objects.get_or_create(
                school=guardian.school,
                student_id=student_id,
                guardian=guardian,
                defaults={"is_primary": False},
            )
        return guardian
SchoolClassSerializer = school_serializer(SchoolClass)
SchoolNotificationSerializer = school_serializer(SchoolNotification)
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


class OperationalRecordSerializer(SchoolOwnedSerializer):
    class Meta:
        model = OperationalRecord
        fields = "__all__"
        read_only_fields = ("id", "school", "created_at", "updated_at", "created_by")

    def validate(self, attrs):
        attrs = super().validate(attrs)
        module = attrs.get("module", self.instance.module if self.instance else None)
        record_type = attrs.get("record_type", self.instance.record_type if self.instance else "")
        reference = attrs.get("reference", self.instance.reference if self.instance else "")
        title = attrs.get("title", self.instance.title if self.instance else "")
        payload = attrs.get("payload", self.instance.payload if self.instance else {})
        status_value = attrs.get("status", self.instance.status if self.instance else "active")
        if not isinstance(payload, dict):
            raise serializers.ValidationError({"payload": "Operational details must be a JSON object."})
        if not reference.strip() or not title.strip() or not record_type.strip():
            raise serializers.ValidationError("Reference, record type and title are required.")
        allowed = {
            "library": {"book", "loan", "reservation"},
            "transport": {"vehicle", "driver", "route", "stop", "allocation", "inspection"},
            "facilities": {"building", "space", "asset", "maintenance", "inspection"},
            "hr": {"employee", "attendance", "leave", "payroll"},
            "inventory": {"item", "movement"},
            "procurement": {"request", "supplier", "purchase_order"},
            "visitors": {"visitor", "visit"},
            "events": {"event"},
        }
        if module not in allowed or record_type not in allowed[module]:
            raise serializers.ValidationError({"record_type": "This record type is not available in the selected workspace."})
        if len(payload) > 60:
            raise serializers.ValidationError({"payload": "Please keep each record to 60 structured fields or fewer."})
        valid_statuses = {
            "active", "in_progress", "completed", "on_loan", "returned", "overdue",
            "on_leave", "approved", "rejected", "archived", "scheduled", "checked_in",
            "checked_out", "draft", "pending_approval", "received", "issued",
        }
        if status_value not in valid_statuses:
            raise serializers.ValidationError({"status": "Choose a recognised workflow status."})

        fields = payload.get("source_fields", {})
        if not isinstance(fields, dict):
            raise serializers.ValidationError({"payload": "Source fields must be an object."})

        def number(key, default=None):
            raw = fields.get(key, payload.get(key, default))
            if raw in (None, ""):
                return None
            try:
                value = float(raw)
            except (TypeError, ValueError):
                raise serializers.ValidationError({"payload": f"{key.replace('_', ' ').title()} must be numeric."})
            if value < 0:
                raise serializers.ValidationError({"payload": f"{key.replace('_', ' ').title()} cannot be negative."})
            return value

        school_id = self.context.get("school_id")
        if module == "library" and record_type == "book":
            copies = number("copies", 1)
            if copies is None or copies < 1 or not copies.is_integer():
                raise serializers.ValidationError({"payload": "A book must have at least one whole copy."})
        if module == "library" and record_type == "loan":
            issued = fields.get("issued_on", "")
            due = fields.get("due_on", "")
            if issued and due and due < issued:
                raise serializers.ValidationError({"payload": "The due date cannot be earlier than the issue date."})
            book_ref = fields.get("book_reference", "")
            book = OperationalRecord.objects.filter(
                school_id=school_id, module="library", record_type="book",
                reference=book_ref, status="active",
            ).first()
            if not book:
                raise serializers.ValidationError({"payload": "Choose an active book accession number from this school's catalogue."})
            try:
                copies = int((book.payload.get("source_fields") or {}).get("copies", 1))
            except (TypeError, ValueError):
                copies = 1
            active_loans = OperationalRecord.objects.filter(
                school_id=school_id, module="library", record_type="loan",
                status="on_loan",
            ).exclude(pk=getattr(self.instance, "pk", None))
            active_loans = [row for row in active_loans if (row.payload.get("source_fields") or {}).get("book_reference") == book_ref]
            if len(active_loans) >= copies:
                raise serializers.ValidationError({"payload": "No available copy remains for this book. Record a return before issuing another loan."})
        if module == "transport" and record_type == "allocation":
            route_code = fields.get("route_code", "")
            student_id = fields.get("student_id", "")
            route = OperationalRecord.objects.filter(
                school_id=school_id, module="transport", record_type="route",
                reference=route_code, status="active",
            ).first()
            if not route:
                raise serializers.ValidationError({"payload": "Choose an active route registered by this school."})
            route_fields = route.payload.get("source_fields") or {}
            capacity = number("route_capacity", route_fields.get("capacity"))
            if capacity is not None:
                existing = OperationalRecord.objects.filter(
                    school_id=school_id, module="transport", record_type="allocation",
                    status="active",
                ).exclude(pk=getattr(self.instance, "pk", None))
                count = sum(1 for row in existing if (row.payload.get("source_fields") or {}).get("route_code") == route_code)
                if count >= capacity:
                    raise serializers.ValidationError({"payload": "This route has reached its registered seat capacity."})
            duplicate = OperationalRecord.objects.filter(
                school_id=school_id, module="transport", record_type="allocation",
                status="active",
            ).exclude(pk=getattr(self.instance, "pk", None))
            if any((row.payload.get("source_fields") or {}).get("student_id") == student_id for row in duplicate):
                raise serializers.ValidationError({"payload": "This student already has an active transport allocation."})
        if module == "inventory" and record_type == "movement":
            quantity = number("quantity")
            if quantity is None or quantity <= 0:
                raise serializers.ValidationError({"payload": "Stock movement quantity must be greater than zero."})
            movement = str(fields.get("movement_type", "")).strip().lower()
            if movement not in {"received", "issued", "adjustment"}:
                raise serializers.ValidationError({"payload": "Movement type must be Received, Issued or Adjustment."})
            if movement == "issued":
                item_code = fields.get("item_code", "")
                movements = OperationalRecord.objects.filter(
                    school_id=school_id, module="inventory", record_type="movement",
                ).exclude(pk=getattr(self.instance, "pk", None))
                balance = 0.0
                for row in movements:
                    row_fields = row.payload.get("source_fields") or {}
                    if row_fields.get("item_code") != item_code:
                        continue
                    try:
                        qty = float(row_fields.get("quantity", 0))
                    except (TypeError, ValueError):
                        qty = 0.0
                    movement_type = str(row_fields.get("movement_type", "")).lower()
                    balance += qty if movement_type == "received" else (-qty if movement_type == "issued" else 0)
                if quantity > balance:
                    raise serializers.ValidationError({"payload": f"Insufficient stock. Available quantity: {balance:g}."})
        return attrs
