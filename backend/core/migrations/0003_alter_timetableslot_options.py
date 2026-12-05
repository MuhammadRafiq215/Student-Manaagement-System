from django.db import migrations


class Migration(migrations.Migration):
    dependencies = [("core", "0002_school_operations")]
    operations = [
        migrations.AlterModelOptions(
            name="timetableslot",
            options={"ordering": ["weekday", "starts_at"]},
        ),
    ]
