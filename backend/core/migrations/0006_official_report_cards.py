import uuid

from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0005_unique_guardian_account"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="AcademicPeriod",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("name", models.CharField(max_length=80)),
                ("starts_on", models.DateField()),
                ("ends_on", models.DateField()),
                ("is_current", models.BooleanField(default=False)),
                ("academic_year", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="periods", to="core.academicyear")),
                ("school", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to="core.school")),
            ],
            options={"ordering": ["starts_on", "name"]},
        ),
        migrations.CreateModel(
            name="GradingScale",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("name", models.CharField(max_length=100)),
                ("is_default", models.BooleanField(default=False)),
                ("created_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="created_grading_scales", to=settings.AUTH_USER_MODEL)),
                ("school", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to="core.school")),
            ],
            options={"ordering": ["name"]},
        ),
        migrations.CreateModel(
            name="GradingBand",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("grade", models.CharField(max_length=12)),
                ("descriptor", models.CharField(blank=True, max_length=100)),
                ("minimum_percent", models.DecimalField(decimal_places=2, max_digits=5)),
                ("maximum_percent", models.DecimalField(decimal_places=2, max_digits=5)),
                ("grade_point", models.DecimalField(blank=True, decimal_places=2, max_digits=4, null=True)),
                ("grading_scale", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="bands", to="core.gradingscale")),
                ("school", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to="core.school")),
            ],
            options={"ordering": ["-minimum_percent", "grade"]},
        ),
        migrations.CreateModel(
            name="ReportCard",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("status", models.CharField(choices=[("draft", "Draft"), ("submitted", "Submitted for review"), ("approved", "Approved"), ("published", "Published")], default="draft", max_length=12)),
                ("overall_percentage", models.DecimalField(blank=True, decimal_places=2, max_digits=5, null=True)),
                ("overall_grade", models.CharField(blank=True, max_length=12)),
                ("teacher_comment", models.TextField(blank=True)),
                ("principal_comment", models.TextField(blank=True)),
                ("submitted_at", models.DateTimeField(blank=True, null=True)),
                ("approved_at", models.DateTimeField(blank=True, null=True)),
                ("published_at", models.DateTimeField(blank=True, null=True)),
                ("academic_period", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="report_cards", to="core.academicperiod")),
                ("approved_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="approved_official_report_cards", to=settings.AUTH_USER_MODEL)),
                ("created_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="created_official_report_cards", to=settings.AUTH_USER_MODEL)),
                ("grading_scale", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="report_cards", to="core.gradingscale")),
                ("published_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="published_official_report_cards", to=settings.AUTH_USER_MODEL)),
                ("school", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to="core.school")),
                ("school_class", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="report_cards", to="core.schoolclass")),
                ("student", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="official_report_cards", to="core.student")),
                ("submitted_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="submitted_official_report_cards", to=settings.AUTH_USER_MODEL)),
            ],
            options={"ordering": ["student__last_name", "student__first_name"]},
        ),
        migrations.CreateModel(
            name="ReportCardSubject",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("subject_name", models.CharField(max_length=100)),
                ("percentage", models.DecimalField(blank=True, decimal_places=2, max_digits=5, null=True)),
                ("grade_label", models.CharField(blank=True, max_length=12)),
                ("assessments_recorded", models.PositiveSmallIntegerField(default=0)),
                ("teacher_comment", models.CharField(blank=True, max_length=500)),
                ("class_subject", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="report_card_subjects", to="core.classsubject")),
                ("report_card", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="subjects", to="core.reportcard")),
                ("school", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to="core.school")),
            ],
            options={"ordering": ["subject_name"]},
        ),
        migrations.AddConstraint(
            model_name="academicperiod",
            constraint=models.UniqueConstraint(fields=("school", "academic_year", "name"), name="unique_academic_period_name"),
        ),
        migrations.AddConstraint(
            model_name="academicperiod",
            constraint=models.UniqueConstraint(condition=models.Q(is_current=True), fields=("school", "academic_year"), name="unique_current_period_per_year"),
        ),
        migrations.AddConstraint(
            model_name="academicperiod",
            constraint=models.CheckConstraint(condition=models.Q(ends_on__gt=models.F("starts_on")), name="academic_period_positive_duration"),
        ),
        migrations.AddConstraint(
            model_name="gradingscale",
            constraint=models.UniqueConstraint(fields=("school", "name"), name="unique_grading_scale_name"),
        ),
        migrations.AddConstraint(
            model_name="gradingscale",
            constraint=models.UniqueConstraint(condition=models.Q(is_default=True), fields=("school",), name="unique_default_grading_scale"),
        ),
        migrations.AddConstraint(
            model_name="gradingband",
            constraint=models.UniqueConstraint(fields=("grading_scale", "grade"), name="unique_grade_per_scale"),
        ),
        migrations.AddConstraint(
            model_name="gradingband",
            constraint=models.CheckConstraint(
                condition=(
                    models.Q(minimum_percent__gte=0)
                    & models.Q(maximum_percent__lte=100)
                    & models.Q(maximum_percent__gt=models.F("minimum_percent"))
                ),
                name="grading_band_valid_range",
            ),
        ),
        migrations.AddConstraint(
            model_name="reportcard",
            constraint=models.UniqueConstraint(fields=("school", "student", "academic_period"), name="unique_report_card_per_student_period"),
        ),
        migrations.AddConstraint(
            model_name="reportcardsubject",
            constraint=models.UniqueConstraint(fields=("report_card", "class_subject"), name="unique_report_card_subject"),
        ),
    ]
