import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models
import uuid


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0013_campuses_staff_assignment"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="Department",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("name", models.CharField(max_length=120)),
                ("code", models.CharField(max_length=30)),
                ("description", models.CharField(blank=True, max_length=300)),
                ("is_active", models.BooleanField(default=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("school", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="departments", to="core.school")),
            ],
            options={"ordering": ["name"]},
        ),
        migrations.AddConstraint(
            model_name="department",
            constraint=models.UniqueConstraint(fields=("school", "code"), name="unique_department_code_per_school"),
        ),
        migrations.AddConstraint(
            model_name="department",
            constraint=models.UniqueConstraint(fields=("school", "name"), name="unique_department_name_per_school"),
        ),
        migrations.AddField(
            model_name="schoolclass",
            name="campus",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="classes", to="core.campus"),
        ),
        migrations.AddField(
            model_name="schoolmembership",
            name="campus",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="memberships", to="core.campus"),
        ),
        migrations.AddField(
            model_name="staffprofile",
            name="department_record",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="staff", to="core.department"),
        ),
        migrations.AddField(
            model_name="accountactiontoken",
            name="staff_profile",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.CASCADE, related_name="account_action_tokens", to="core.staffprofile"),
        ),
        migrations.AddField(
            model_name="accountactiontoken",
            name="invited_role",
            field=models.CharField(blank=True, max_length=20),
        ),
        migrations.AlterField(
            model_name="accountactiontoken",
            name="purpose",
            field=models.CharField(choices=[("email_verification", "Email verification"), ("password_reset", "Password reset"), ("student_invitation", "Student invitation"), ("staff_invitation", "Staff invitation")], max_length=24),
        ),
    ]
