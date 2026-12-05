import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0001_initial"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name="student",
            name="user",
            field=models.OneToOneField(
                blank=True, help_text="Optional login account linked to this student profile.",
                null=True, on_delete=django.db.models.deletion.SET_NULL,
                related_name="student_profile", to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.CreateModel(
            name="GuardianStudentLink",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("relationship", models.CharField(
                    choices=[("mother", "Mother"), ("father", "Father"), ("guardian", "Legal guardian"), ("other", "Other")],
                    default="guardian", max_length=20,
                )),
                ("is_active", models.BooleanField(default=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("guardian", models.ForeignKey(
                    on_delete=django.db.models.deletion.CASCADE, related_name="ward_links",
                    to=settings.AUTH_USER_MODEL,
                )),
                ("school", models.ForeignKey(
                    on_delete=django.db.models.deletion.CASCADE, related_name="guardian_links", to="core.school",
                )),
                ("student", models.ForeignKey(
                    on_delete=django.db.models.deletion.CASCADE, related_name="guardian_links", to="core.student",
                )),
            ],
            options={"ordering": ["student__last_name", "student__first_name"]},
        ),
        migrations.AddConstraint(
            model_name="guardianstudentlink",
            constraint=models.UniqueConstraint(fields=("student", "guardian"), name="unique_guardian_student_link"),
        ),
    ]
