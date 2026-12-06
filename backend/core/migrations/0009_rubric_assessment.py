import uuid

from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0008_family_messages"),
    ]

    operations = [
        migrations.CreateModel(
            name="AssignmentRubricCriterion",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("title", models.CharField(max_length=120)),
                ("description", models.CharField(blank=True, max_length=500)),
                ("maximum_points", models.DecimalField(decimal_places=2, max_digits=8)),
                ("position", models.PositiveSmallIntegerField(default=0)),
                ("school", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to="core.school")),
                ("assignment", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="rubric_criteria", to="core.assignment")),
            ],
            options={"ordering": ["position", "created_at"]},
        ),
        migrations.AddConstraint(
            model_name="assignmentrubriccriterion",
            constraint=models.UniqueConstraint(fields=("assignment", "position"), name="unique_assignment_rubric_position"),
        ),
        migrations.AddConstraint(
            model_name="assignmentrubriccriterion",
            constraint=models.CheckConstraint(condition=models.Q(("maximum_points__gt", 0)), name="rubric_criterion_positive_points"),
        ),
        migrations.CreateModel(
            name="AssignmentCriterionScore",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("score", models.DecimalField(decimal_places=2, max_digits=8)),
                ("feedback", models.CharField(blank=True, max_length=500)),
                ("school", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to="core.school")),
                ("criterion", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="scores", to="core.assignmentrubriccriterion")),
                ("submission", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="criterion_scores", to="core.assignmentsubmission")),
            ],
            options={"ordering": ["criterion__position", "criterion__title"]},
        ),
        migrations.AddConstraint(
            model_name="assignmentcriterionscore",
            constraint=models.UniqueConstraint(fields=("submission", "criterion"), name="unique_submission_criterion_score"),
        ),
        migrations.AddConstraint(
            model_name="assignmentcriterionscore",
            constraint=models.CheckConstraint(condition=models.Q(("score__gte", 0)), name="criterion_score_nonnegative"),
        ),
    ]
