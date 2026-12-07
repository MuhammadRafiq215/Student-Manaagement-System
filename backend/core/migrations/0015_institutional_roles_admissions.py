# Generated for Northstar institutional role and admissions lifecycle support.
import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0014_departments_staff_invitations"),
    ]

    operations = [
        migrations.AlterField(
            model_name="schoolmembership",
            name="role",
            field=models.CharField(
                choices=[
                    ("owner", "Owner"),
                    ("admin", "Administrator"),
                    ("principal", "Principal"),
                    ("department_head", "Department head"),
                    ("teacher", "Teacher"),
                    ("student", "Student"),
                    ("guardian", "Parent / Guardian"),
                ],
                max_length=20,
            ),
        ),
        migrations.AddField(
            model_name="schoolmembership",
            name="department",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="memberships",
                to="core.department",
            ),
        ),
        migrations.AlterField(
            model_name="admissionapplication",
            name="status",
            field=models.CharField(
                choices=[
                    ("draft", "Draft"),
                    ("submitted", "Submitted"),
                    ("under_review", "Under review"),
                    ("offered", "Offer made"),
                    ("accepted", "Accepted"),
                    ("enrolled", "Enrolled"),
                    ("rejected", "Rejected"),
                    ("withdrawn", "Withdrawn"),
                ],
                default="draft",
                max_length=20,
            ),
        ),
        migrations.AddField(
            model_name="admissionapplication",
            name="student",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="admission_applications",
                to="core.student",
            ),
        ),
    ]
