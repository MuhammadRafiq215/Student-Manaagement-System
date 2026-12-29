# Stable ordering for paginated academic register collections.
from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0015_institutional_roles_admissions"),
    ]

    operations = [
        migrations.AlterModelOptions(
            name="classsubject",
            options={"ordering": ["school_id", "school_class_id", "subject_id", "pk"]},
        ),
        migrations.AlterModelOptions(
            name="gradeentry",
            options={"ordering": ["school_id", "assessment_id", "student_id", "pk"]},
        ),
    ]
