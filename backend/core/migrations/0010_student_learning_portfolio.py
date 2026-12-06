import uuid

from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0009_rubric_assessment"),
    ]

    operations = [
        migrations.CreateModel(
            name="StudentPortfolioEntry",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("caption", models.CharField(blank=True, max_length=500)),
                ("school", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to="core.school")),
                ("student", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="portfolio_entries", to="core.student")),
                ("submission", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="portfolio_entries", to="core.assignmentsubmission")),
            ],
            options={"ordering": ["-created_at"]},
        ),
        migrations.AddConstraint(
            model_name="studentportfolioentry",
            constraint=models.UniqueConstraint(fields=("student", "submission"), name="unique_student_portfolio_submission"),
        ),
        migrations.CreateModel(
            name="StudentLearningReflection",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("title", models.CharField(max_length=120)),
                ("body", models.TextField(max_length=3000)),
                ("school", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to="core.school")),
                ("student", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="learning_reflections", to="core.student")),
            ],
            options={"ordering": ["-created_at"]},
        ),
        migrations.CreateModel(
            name="StudentLearningGoal",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("title", models.CharField(max_length=120)),
                ("description", models.CharField(blank=True, max_length=1000)),
                ("target_date", models.DateField(blank=True, null=True)),
                ("status", models.CharField(choices=[("active", "In progress"), ("completed", "Completed")], default="active", max_length=12)),
                ("completed_at", models.DateTimeField(blank=True, null=True)),
                ("school", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to="core.school")),
                ("student", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="learning_goals", to="core.student")),
            ],
            options={"ordering": ["status", "target_date", "-created_at"]},
        ),
    ]
