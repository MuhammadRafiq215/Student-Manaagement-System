import uuid

from django.conf import settings
from django.db import models


class School(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=180)
    slug = models.SlugField(max_length=100, unique=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return self.name


class SchoolMembership(models.Model):
    class Role(models.TextChoices):
        OWNER = "owner", "Owner"
        ADMIN = "admin", "Administrator"
        TEACHER = "teacher", "Teacher"
        STUDENT = "student", "Student"
        GUARDIAN = "guardian", "Parent / Guardian"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="school_memberships")
    school = models.ForeignKey(School, on_delete=models.CASCADE, related_name="memberships")
    role = models.CharField(max_length=20, choices=Role.choices)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "school"], name="unique_user_school_membership")
        ]
        ordering = ["school__name", "user__username"]

    def __str__(self):
        return f"{self.user} · {self.school} · {self.role}"


class Student(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        INACTIVE = "inactive", "Inactive"
        WITHDRAWN = "withdrawn", "Withdrawn"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    school = models.ForeignKey(School, on_delete=models.PROTECT, related_name="students")
    admission_number = models.CharField(max_length=40)
    first_name = models.CharField(max_length=100)
    last_name = models.CharField(max_length=100)
    email = models.EmailField(blank=True)
    grade = models.CharField(max_length=40, blank=True)
    section = models.CharField(max_length=40, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE)
    joined_on = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["school", "admission_number"], name="unique_admission_number_per_school")
        ]
        ordering = ["last_name", "first_name"]

    def __str__(self):
        return f"{self.admission_number} · {self.first_name} {self.last_name}"


class SchoolRecord(models.Model):
    """Shared audit timestamps for school-owned operational records."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    school = models.ForeignKey(School, on_delete=models.PROTECT)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        abstract = True


class Guardian(SchoolRecord):
    full_name = models.CharField(max_length=180)
    email = models.EmailField(blank=True)
    phone = models.CharField(max_length=40, blank=True)
    relationship = models.CharField(max_length=40, blank=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                             on_delete=models.SET_NULL, related_name="guardian_profiles")

    class Meta:
        ordering = ["full_name"]
        constraints = [
            models.UniqueConstraint(
                fields=["school", "email"],
                condition=~models.Q(email=""),
                name="unique_guardian_email_per_school",
            ),
            models.UniqueConstraint(
                fields=["school", "user"],
                condition=models.Q(user__isnull=False),
                name="unique_guardian_account_per_school",
            ),
        ]

    def __str__(self):
        return self.full_name


class StudentGuardian(SchoolRecord):
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="guardian_links")
    guardian = models.ForeignKey(Guardian, on_delete=models.CASCADE, related_name="student_links")
    is_primary = models.BooleanField(default=False)
    receives_academic_updates = models.BooleanField(default=True)
    receives_billing_updates = models.BooleanField(default=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["school", "student", "guardian"], name="unique_student_guardian_link")]
        ordering = ["-is_primary", "guardian__full_name"]


class AdmissionApplication(SchoolRecord):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        SUBMITTED = "submitted", "Submitted"
        UNDER_REVIEW = "under_review", "Under review"
        OFFERED = "offered", "Offer made"
        ACCEPTED = "accepted", "Accepted"
        REJECTED = "rejected", "Rejected"
        WITHDRAWN = "withdrawn", "Withdrawn"

    application_number = models.CharField(max_length=40)
    applicant_first_name = models.CharField(max_length=100)
    applicant_last_name = models.CharField(max_length=100)
    date_of_birth = models.DateField(null=True, blank=True)
    applying_for_grade = models.CharField(max_length=40)
    guardian_name = models.CharField(max_length=180)
    guardian_email = models.EmailField()
    guardian_phone = models.CharField(max_length=40, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.DRAFT)
    submitted_at = models.DateTimeField(null=True, blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [models.UniqueConstraint(fields=["school", "application_number"], name="unique_application_number_per_school")]

    def __str__(self):
        return f"{self.application_number} · {self.applicant_first_name} {self.applicant_last_name}"


class AcademicYear(SchoolRecord):
    name = models.CharField(max_length=80)
    starts_on = models.DateField()
    ends_on = models.DateField()
    is_current = models.BooleanField(default=False)

    class Meta:
        ordering = ["-starts_on"]
        constraints = [models.UniqueConstraint(fields=["school", "name"], name="unique_academic_year_per_school")]

    def __str__(self):
        return self.name


class SchoolClass(SchoolRecord):
    name = models.CharField(max_length=80)
    grade_level = models.CharField(max_length=40)
    section = models.CharField(max_length=40, blank=True)
    academic_year = models.ForeignKey(AcademicYear, on_delete=models.PROTECT, related_name="classes")
    room = models.CharField(max_length=40, blank=True)

    class Meta:
        ordering = ["grade_level", "section", "name"]
        constraints = [models.UniqueConstraint(fields=["school", "academic_year", "grade_level", "section"], name="unique_class_section_per_year")]

    def __str__(self):
        return f"{self.name} · {self.academic_year}"


class Subject(SchoolRecord):
    name = models.CharField(max_length=100)
    code = models.CharField(max_length=30, blank=True)

    class Meta:
        ordering = ["name"]
        constraints = [models.UniqueConstraint(fields=["school", "name"], name="unique_subject_name_per_school")]

    def __str__(self):
        return self.name


class ClassSubject(SchoolRecord):
    school_class = models.ForeignKey(SchoolClass, on_delete=models.CASCADE, related_name="class_subjects")
    subject = models.ForeignKey(Subject, on_delete=models.PROTECT, related_name="class_assignments")
    teacher = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    weekly_periods = models.PositiveSmallIntegerField(default=1)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["school", "school_class", "subject"], name="unique_subject_per_class")]


class TimetableSlot(SchoolRecord):
    class Weekday(models.IntegerChoices):
        MONDAY = 0, "Monday"
        TUESDAY = 1, "Tuesday"
        WEDNESDAY = 2, "Wednesday"
        THURSDAY = 3, "Thursday"
        FRIDAY = 4, "Friday"
        SATURDAY = 5, "Saturday"
        SUNDAY = 6, "Sunday"

    class_subject = models.ForeignKey(ClassSubject, on_delete=models.CASCADE, related_name="timetable_slots")
    weekday = models.PositiveSmallIntegerField(choices=Weekday.choices)
    starts_at = models.TimeField()
    ends_at = models.TimeField()
    room = models.CharField(max_length=40, blank=True)

    class Meta:
        ordering = ["weekday", "starts_at"]
        constraints = [models.CheckConstraint(condition=models.Q(ends_at__gt=models.F("starts_at")), name="timetable_slot_positive_duration")]


class ClassEnrollment(SchoolRecord):
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="class_enrollments")
    school_class = models.ForeignKey(SchoolClass, on_delete=models.PROTECT, related_name="enrollments")
    enrolled_on = models.DateField()
    left_on = models.DateField(null=True, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["school", "student", "school_class"], name="unique_student_class_enrollment")]


class AttendanceRecord(SchoolRecord):
    class Status(models.TextChoices):
        PRESENT = "present", "Present"
        ABSENT = "absent", "Absent"
        LATE = "late", "Late"
        EXCUSED = "excused", "Excused"

    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="attendance_records")
    school_class = models.ForeignKey(SchoolClass, on_delete=models.PROTECT, related_name="attendance_records")
    attendance_date = models.DateField()
    status = models.CharField(max_length=12, choices=Status.choices)
    note = models.CharField(max_length=240, blank=True)
    marked_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)

    class Meta:
        ordering = ["-attendance_date", "student__last_name"]
        constraints = [models.UniqueConstraint(fields=["school", "student", "attendance_date"], name="unique_student_attendance_per_day")]


class Assessment(SchoolRecord):
    title = models.CharField(max_length=180)
    class_subject = models.ForeignKey(ClassSubject, on_delete=models.PROTECT, related_name="assessments")
    assessment_date = models.DateField()
    maximum_score = models.DecimalField(max_digits=8, decimal_places=2)
    weight_percent = models.DecimalField(max_digits=5, decimal_places=2, default=100)

    class Meta:
        ordering = ["-assessment_date", "title"]


class GradeEntry(SchoolRecord):
    assessment = models.ForeignKey(Assessment, on_delete=models.CASCADE, related_name="grade_entries")
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="grade_entries")
    score = models.DecimalField(max_digits=8, decimal_places=2)
    feedback = models.CharField(max_length=500, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["school", "assessment", "student"], name="unique_grade_per_assessment_student")]


class StaffProfile(SchoolRecord):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="staff_profiles")
    employee_number = models.CharField(max_length=40)
    full_name = models.CharField(max_length=180)
    email = models.EmailField(blank=True)
    department = models.CharField(max_length=100, blank=True)
    job_title = models.CharField(max_length=100)
    joined_on = models.DateField(null=True, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["full_name"]
        constraints = [models.UniqueConstraint(fields=["school", "employee_number"], name="unique_employee_number_per_school")]


class FeeInvoice(SchoolRecord):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        ISSUED = "issued", "Issued"
        PART_PAID = "part_paid", "Part paid"
        PAID = "paid", "Paid"
        OVERDUE = "overdue", "Overdue"
        VOID = "void", "Void"

    student = models.ForeignKey(Student, on_delete=models.PROTECT, related_name="fee_invoices")
    invoice_number = models.CharField(max_length=40)
    description = models.CharField(max_length=180)
    amount_due = models.DecimalField(max_digits=10, decimal_places=2)
    due_date = models.DateField()
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.DRAFT)

    class Meta:
        ordering = ["-created_at"]
        constraints = [models.UniqueConstraint(fields=["school", "invoice_number"], name="unique_invoice_number_per_school")]


class FeePayment(SchoolRecord):
    class Method(models.TextChoices):
        CASH = "cash", "Cash"
        BANK = "bank", "Bank transfer"
        ONLINE = "online", "Online"
        OTHER = "other", "Other"

    invoice = models.ForeignKey(FeeInvoice, on_delete=models.PROTECT, related_name="payments")
    amount = models.DecimalField(max_digits=10, decimal_places=2)
    paid_on = models.DateField()
    method = models.CharField(max_length=12, choices=Method.choices, default=Method.OTHER)
    reference = models.CharField(max_length=100, blank=True)


class SchoolNotification(SchoolRecord):
    recipient = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.CASCADE, related_name="school_notifications")
    title = models.CharField(max_length=180)
    message = models.TextField()
    category = models.CharField(max_length=40, blank=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]


class AuditEvent(SchoolRecord):
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    action = models.CharField(max_length=80)
    object_type = models.CharField(max_length=100)
    object_id = models.CharField(max_length=80, blank=True)
    details = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["-created_at"]


class SchoolAnnouncement(SchoolRecord):
    class Audience(models.TextChoices):
        ALL_SCHOOL = "all_school", "Everyone in the school"
        PARENTS_GUARDIANS = "parents_guardians", "Parents and guardians"
        STUDENTS = "students", "Students"
        TEACHERS = "teachers", "Teachers"

    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        PUBLISHED = "published", "Published"
        ARCHIVED = "archived", "Archived"

    title = models.CharField(max_length=180)
    message = models.TextField()
    category = models.CharField(max_length=40, blank=True)
    audience = models.CharField(max_length=24, choices=Audience.choices, default=Audience.ALL_SCHOOL)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.DRAFT)
    published_at = models.DateTimeField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="created_school_announcements",
    )
    published_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="published_school_announcements",
    )

    class Meta:
        ordering = ["-published_at", "-created_at"]

    def __str__(self):
        return self.title
