from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0004_school_announcement"),
    ]

    operations = [
        migrations.AddConstraint(
            model_name="guardian",
            constraint=models.UniqueConstraint(
                condition=models.Q(user__isnull=False),
                fields=("school", "user"),
                name="unique_guardian_account_per_school",
            ),
        ),
    ]
