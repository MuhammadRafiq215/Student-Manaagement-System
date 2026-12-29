import uuid

from django.conf import settings
from django.db import models
from django.utils import timezone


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
        PRINCIPAL = "principal", "Principal"
        DEPARTMENT_HEAD = "department_head", "Department head"
        TEACHER = "teacher", "Teacher"
        STUDENT = "student", "Student"
        GUARDIAN = "guardian", "Parent / Guardian"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="school_memberships")
    school = models.ForeignKey(School, on_delete=models.CASCADE, related_name="memberships")
    role = models.CharField(max_length=20, choices=Role.choices)
    is_active = models.BooleanField(default=True)
    campus = models.ForeignKey("Campus", null=True, blank=True, on_delete=models.PROTECT, related_name="memberships")
    department = models.ForeignKey("Department", null=True, blank=True, on_delete=models.PROTECT, related_name="memberships")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["user", "school"], name="unique_user_school_membership")
        ]
        ordering = ["school__name", "user__username"]

    def __str__(self):
        return f"{self.user} · {self.school} · {self.role}"


class Department(models.Model):
    """School-owned department used to organise staff teams."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    school = models.ForeignKey(School, on_delete=models.PROTECT, related_name="departments")
    name = models.CharField(max_length=120)
    code = models.CharField(max_length=30)
    description = models.CharField(max_length=300, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(fields=["school", "code"], name="unique_department_code_per_school"),
            models.UniqueConstraint(fields=["school", "name"], name="unique_department_name_per_school"),
        ]

    def __str__(self):
        return f"{self.name} · {self.school.name}"


class Campus(models.Model):
    """A physical school site belonging to one institution."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    school = models.ForeignKey(School, on_delete=models.PROTECT, related_name="campuses")
    name = models.CharField(max_length=160)
    code = models.CharField(max_length=30)
    address = models.CharField(max_length=240, blank=True)
    city = models.CharField(max_length=100, blank=True)
    region = models.CharField(max_length=100, blank=True)
    postal_code = models.CharField(max_length=24, blank=True)
    country = models.CharField(max_length=100, blank=True)
    phone = models.CharField(max_length=40, blank=True)
    email = models.EmailField(blank=True)
    is_main = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-is_main", "name"]
        constraints = [
            models.UniqueConstraint(fields=["school", "code"], name="unique_campus_code_per_school"),
            models.UniqueConstraint(fields=["school"], condition=models.Q(is_main=True), name="unique_main_campus_per_school"),
        ]

    def __str__(self):
        return f"{self.name} · {self.school.name}"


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
    user = models.OneToOneField(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="student_profile")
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
        ENROLLED = "enrolled", "Enrolled"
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
    student = models.ForeignKey(Student, null=True, blank=True, on_delete=models.PROTECT, related_name="admission_applications")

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
    campus = models.ForeignKey(Campus, null=True, blank=True, on_delete=models.PROTECT, related_name="classes")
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
        # Stable, index-friendly ordering prevents pagination from shuffling
        # class-subject rows when the database returns tied/unspecified rows.
        ordering = ["school_id", "school_class_id", "subject_id", "pk"]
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


class AcademicPeriod(SchoolRecord):
    academic_year = models.ForeignKey(AcademicYear, on_delete=models.PROTECT, related_name="periods")
    name = models.CharField(max_length=80)
    starts_on = models.DateField()
    ends_on = models.DateField()
    is_current = models.BooleanField(default=False)

    class Meta:
        ordering = ["starts_on", "name"]
        constraints = [
            models.UniqueConstraint(fields=["school", "academic_year", "name"], name="unique_academic_period_name"),
            models.UniqueConstraint(
                fields=["school", "academic_year"],
                condition=models.Q(is_current=True),
                name="unique_current_period_per_year",
            ),
            models.CheckConstraint(condition=models.Q(ends_on__gt=models.F("starts_on")), name="academic_period_positive_duration"),
        ]

    def __str__(self):
        return f"{self.name} · {self.academic_year.name}"


class GradingScale(SchoolRecord):
    name = models.CharField(max_length=100)
    is_default = models.BooleanField(default=False)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="created_grading_scales",
    )

    class Meta:
        ordering = ["name"]
        constraints = [
            models.UniqueConstraint(fields=["school", "name"], name="unique_grading_scale_name"),
            models.UniqueConstraint(
                fields=["school"], condition=models.Q(is_default=True),
                name="unique_default_grading_scale",
            ),
        ]

    def __str__(self):
        return self.name


class GradingBand(SchoolRecord):
    grading_scale = models.ForeignKey(GradingScale, on_delete=models.CASCADE, related_name="bands")
    grade = models.CharField(max_length=12)
    descriptor = models.CharField(max_length=100, blank=True)
    minimum_percent = models.DecimalField(max_digits=5, decimal_places=2)
    maximum_percent = models.DecimalField(max_digits=5, decimal_places=2)
    grade_point = models.DecimalField(max_digits=4, decimal_places=2, null=True, blank=True)

    class Meta:
        ordering = ["-minimum_percent", "grade"]
        constraints = [
            models.UniqueConstraint(fields=["grading_scale", "grade"], name="unique_grade_per_scale"),
            models.CheckConstraint(
                condition=(
                    models.Q(minimum_percent__gte=0)
                    & models.Q(maximum_percent__lte=100)
                    & models.Q(maximum_percent__gt=models.F("minimum_percent"))
                ),
                name="grading_band_valid_range",
            ),
        ]

    def __str__(self):
        return f"{self.grade} · {self.minimum_percent}–{self.maximum_percent}%"


class ReportCard(SchoolRecord):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        SUBMITTED = "submitted", "Submitted for review"
        APPROVED = "approved", "Approved"
        PUBLISHED = "published", "Published"

    student = models.ForeignKey(Student, on_delete=models.PROTECT, related_name="official_report_cards")
    school_class = models.ForeignKey(SchoolClass, on_delete=models.PROTECT, related_name="report_cards")
    academic_period = models.ForeignKey(AcademicPeriod, on_delete=models.PROTECT, related_name="report_cards")
    grading_scale = models.ForeignKey(GradingScale, on_delete=models.PROTECT, related_name="report_cards")
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.DRAFT)
    overall_percentage = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    overall_grade = models.CharField(max_length=12, blank=True)
    teacher_comment = models.TextField(blank=True)
    principal_comment = models.TextField(blank=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="created_official_report_cards",
    )
    submitted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="submitted_official_report_cards",
    )
    approved_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="approved_official_report_cards",
    )
    published_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True,
        on_delete=models.SET_NULL, related_name="published_official_report_cards",
    )
    submitted_at = models.DateTimeField(null=True, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    published_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["student__last_name", "student__first_name"]
        constraints = [
            models.UniqueConstraint(
                fields=["school", "student", "academic_period"],
                name="unique_report_card_per_student_period",
            ),
        ]

    def __str__(self):
        return f"{self.student} · {self.academic_period}"


class ReportCardSubject(SchoolRecord):
    report_card = models.ForeignKey(ReportCard, on_delete=models.CASCADE, related_name="subjects")
    class_subject = models.ForeignKey(ClassSubject, on_delete=models.PROTECT, related_name="report_card_subjects")
    subject_name = models.CharField(max_length=100)
    percentage = models.DecimalField(max_digits=5, decimal_places=2, null=True, blank=True)
    grade_label = models.CharField(max_length=12, blank=True)
    assessments_recorded = models.PositiveSmallIntegerField(default=0)
    teacher_comment = models.CharField(max_length=500, blank=True)

    class Meta:
        ordering = ["subject_name"]
        constraints = [
            models.UniqueConstraint(
                fields=["report_card", "class_subject"],
                name="unique_report_card_subject",
            ),
        ]


class Assessment(SchoolRecord):
    title = models.CharField(max_length=180)
    class_subject = models.ForeignKey(ClassSubject, on_delete=models.PROTECT, related_name="assessments")
    assessment_date = models.DateField()
    maximum_score = models.DecimalField(max_digits=8, decimal_places=2)
    weight_percent = models.DecimalField(max_digits=5, decimal_places=2, default=100)

    class Meta:
        ordering = ["-assessment_date", "title"]


class Assignment(SchoolRecord):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        PUBLISHED = "published", "Published"
        CLOSED = "closed", "Closed"

    class_subject = models.ForeignKey(ClassSubject, on_delete=models.PROTECT, related_name="assignments")
    title = models.CharField(max_length=180)
    instructions = models.TextField(blank=True)
    due_at = models.DateTimeField(null=True, blank=True)
    maximum_score = models.DecimalField(max_digits=8, decimal_places=2, default=100)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.DRAFT)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="created_assignments")
    published_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["due_at", "-created_at"]
        constraints = [
            models.CheckConstraint(condition=models.Q(maximum_score__gt=0), name="assignment_positive_max_score"),
        ]

    def __str__(self):
        return self.title


class AssignmentRubricCriterion(SchoolRecord):
    assignment = models.ForeignKey(Assignment, on_delete=models.CASCADE, related_name="rubric_criteria")
    title = models.CharField(max_length=120)
    description = models.CharField(max_length=500, blank=True)
    maximum_points = models.DecimalField(max_digits=8, decimal_places=2)
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ["position", "created_at"]
        constraints = [
            models.UniqueConstraint(fields=["assignment", "position"], name="unique_assignment_rubric_position"),
            models.CheckConstraint(condition=models.Q(maximum_points__gt=0), name="rubric_criterion_positive_points"),
        ]


class AssignmentCriterionScore(SchoolRecord):
    submission = models.ForeignKey("AssignmentSubmission", on_delete=models.CASCADE, related_name="criterion_scores")
    criterion = models.ForeignKey(AssignmentRubricCriterion, on_delete=models.PROTECT, related_name="scores")
    score = models.DecimalField(max_digits=8, decimal_places=2)
    feedback = models.CharField(max_length=500, blank=True)

    class Meta:
        ordering = ["criterion__position", "criterion__title"]
        constraints = [
            models.UniqueConstraint(fields=["submission", "criterion"], name="unique_submission_criterion_score"),
            models.CheckConstraint(condition=models.Q(score__gte=0), name="criterion_score_nonnegative"),
        ]


class AssignmentSubmission(SchoolRecord):
    class Status(models.TextChoices):
        SUBMITTED = "submitted", "Submitted"
        GRADED = "graded", "Graded"
        RETURNED = "returned", "Returned for revision"

    assignment = models.ForeignKey(Assignment, on_delete=models.CASCADE, related_name="submissions")
    student = models.ForeignKey(Student, on_delete=models.PROTECT, related_name="assignment_submissions")
    response_text = models.TextField()
    submitted_at = models.DateTimeField(default=timezone.now)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.SUBMITTED)
    score = models.DecimalField(max_digits=8, decimal_places=2, null=True, blank=True)
    feedback = models.TextField(blank=True)
    graded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="graded_assignment_submissions")
    graded_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-submitted_at"]
        constraints = [
            models.UniqueConstraint(fields=["assignment", "student"], name="unique_assignment_submission_per_student"),
            models.CheckConstraint(condition=models.Q(score__isnull=True) | models.Q(score__gte=0), name="assignment_submission_nonnegative_score"),
        ]


class FamilyMessage(SchoolRecord):
    student = models.ForeignKey(Student, on_delete=models.PROTECT, related_name="family_messages")
    sender = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="sent_family_messages")
    recipient = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="received_family_messages")
    message = models.TextField()
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["created_at"]
        indexes = [
            models.Index(fields=["school", "student", "created_at"], name="family_message_thread_idx"),
            models.Index(fields=["recipient", "read_at"], name="family_message_unread_idx"),
        ]


class AccountActionToken(models.Model):
    class Purpose(models.TextChoices):
        EMAIL_VERIFICATION = "email_verification", "Email verification"
        PASSWORD_RESET = "password_reset", "Password reset"
        STUDENT_INVITATION = "student_invitation", "Student invitation"
        STAFF_INVITATION = "staff_invitation", "Staff invitation"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.CASCADE, related_name="account_action_tokens")
    student = models.ForeignKey(Student, null=True, blank=True, on_delete=models.CASCADE, related_name="account_action_tokens")
    staff_profile = models.ForeignKey("StaffProfile", null=True, blank=True, on_delete=models.CASCADE, related_name="account_action_tokens")
    school = models.ForeignKey(School, null=True, blank=True, on_delete=models.CASCADE, related_name="account_action_tokens")
    purpose = models.CharField(max_length=24, choices=Purpose.choices)
    invited_role = models.CharField(max_length=20, blank=True)
    token_hash = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField()
    consumed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["purpose", "expires_at"], name="account_token_expiry_idx")]


class GradeEntry(SchoolRecord):
    assessment = models.ForeignKey(Assessment, on_delete=models.CASCADE, related_name="grade_entries")
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="grade_entries")
    score = models.DecimalField(max_digits=8, decimal_places=2)
    feedback = models.CharField(max_length=500, blank=True)

    class Meta:
        # Keep gradebook pages deterministic across database engines/workers.
        ordering = ["school_id", "assessment_id", "student_id", "pk"]
        constraints = [models.UniqueConstraint(fields=["school", "assessment", "student"], name="unique_grade_per_assessment_student")]


class StaffProfile(SchoolRecord):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="staff_profiles")
    employee_number = models.CharField(max_length=40)
    full_name = models.CharField(max_length=180)
    email = models.EmailField(blank=True)
    department = models.CharField(max_length=100, blank=True)
    department_record = models.ForeignKey(Department, null=True, blank=True, on_delete=models.PROTECT, related_name="staff")
    job_title = models.CharField(max_length=100)
    campus = models.ForeignKey(Campus, null=True, blank=True, on_delete=models.PROTECT, related_name="staff")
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


class StudentPortfolioEntry(SchoolRecord):
    """A student-curated highlight of one completed written assignment."""

    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="portfolio_entries")
    submission = models.ForeignKey(
        AssignmentSubmission, on_delete=models.PROTECT, related_name="portfolio_entries"
    )
    caption = models.CharField(max_length=500, blank=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["student", "submission"],
                name="unique_student_portfolio_submission",
            ),
        ]


class StudentLearningReflection(SchoolRecord):
    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="learning_reflections")
    title = models.CharField(max_length=120)
    body = models.TextField(max_length=3000)

    class Meta:
        ordering = ["-created_at"]


class StudentLearningGoal(SchoolRecord):
    class Status(models.TextChoices):
        ACTIVE = "active", "In progress"
        COMPLETED = "completed", "Completed"

    student = models.ForeignKey(Student, on_delete=models.CASCADE, related_name="learning_goals")
    title = models.CharField(max_length=120)
    description = models.CharField(max_length=1000, blank=True)
    target_date = models.DateField(null=True, blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.ACTIVE)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["status", "target_date", "-created_at"]


class OperationalRecord(SchoolRecord):
    """Extensible, audited school operations record for non-academic workflows."""
    class Module(models.TextChoices):
        LIBRARY = "library", "Library"
        TRANSPORT = "transport", "Transport"
        FACILITIES = "facilities", "Facilities"
        HR = "hr", "Human resources"
        INVENTORY = "inventory", "Inventory"
        PROCUREMENT = "procurement", "Procurement"
        VISITORS = "visitors", "Visitors"
        EVENTS = "events", "Events"

    module = models.CharField(max_length=20, choices=Module.choices)
    record_type = models.CharField(max_length=40)
    reference = models.CharField(max_length=60)
    title = models.CharField(max_length=180)
    status = models.CharField(max_length=24, default="active")
    payload = models.JSONField(default=dict, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="created_operational_records")

    class Meta:
        ordering = ["module", "record_type", "title"]
        constraints = [
            models.UniqueConstraint(fields=["school", "module", "reference"], name="unique_school_operation_reference"),
        ]
        indexes = [
            models.Index(fields=["school", "module", "record_type"]),
            models.Index(fields=["school", "module", "status"]),
        ]

    def __str__(self):
        return f"{self.module} · {self.reference} · {self.title}"
