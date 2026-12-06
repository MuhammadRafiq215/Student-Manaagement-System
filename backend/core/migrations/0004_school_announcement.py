import uuid

from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0003_alter_timetableslot_options"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="SchoolAnnouncement",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("title", models.CharField(max_length=180)),
                ("message", models.TextField()),
                ("category", models.CharField(blank=True, max_length=40)),
                ("audience", models.CharField(
                    choices=[
                        ("all_school", "Everyone in the school"),
                        ("parents_guardians", "Parents and guardians"),
                        ("students", "Students"),
                        ("teachers", "Teachers"),
                    ],
                    default="all_school", max_length=24,
                )),
                ("status", models.CharField(
                    choices=[("draft", "Draft"), ("published", "Published"), ("archived", "Archived")],
                    default="draft", max_length=12,
                )),
                ("published_at", models.DateTimeField(blank=True, null=True)),
                ("expires_at", models.DateTimeField(blank=True, null=True)),
                ("school", models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, to="core.school")),
                ("created_by", models.ForeignKey(
                    blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL,
                    related_name="created_school_announcements", to=settings.AUTH_USER_MODEL,
                )),
                ("published_by", models.ForeignKey(
                    blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL,
                    related_name="published_school_announcements", to=settings.AUTH_USER_MODEL,
                )),
            ],
            options={"ordering": ["-published_at", "-created_at"]},
        ),
    ]
