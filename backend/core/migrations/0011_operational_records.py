import uuid

from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("core", "0010_student_learning_portfolio"),
    ]

    operations = [
        migrations.CreateModel(
            name="OperationalRecord",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("module", models.CharField(choices=[("library", "Library"), ("transport", "Transport"), ("facilities", "Facilities"), ("hr", "Human resources"), ("inventory", "Inventory"), ("procurement", "Procurement"), ("visitors", "Visitors")], max_length=20)),
                ("record_type", models.CharField(max_length=40)),
                ("reference", models.CharField(max_length=60)),
                ("title", models.CharField(max_length=180)),
                ("status", models.CharField(default="active", max_length=24)),
                ("payload", models.JSONField(blank=True, default=dict)),
                ("created_by", models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="created_operational_records", to=settings.AUTH_USER_MODEL)),
                ("school", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to="core.school")),
            ],
            options={"ordering": ["module", "record_type", "title"]},
        ),
        migrations.AddConstraint(
            model_name="operationalrecord",
            constraint=models.UniqueConstraint(fields=("school", "module", "reference"), name="unique_school_operation_reference"),
        ),
        migrations.AddIndex(
            model_name="operationalrecord",
            index=models.Index(fields=["school", "module", "record_type"], name="core_operat_school__e5313a_idx"),
        ),
        migrations.AddIndex(
            model_name="operationalrecord",
            index=models.Index(fields=["school", "module", "status"], name="core_operat_school__4bb9c8_idx"),
        ),
    ]
