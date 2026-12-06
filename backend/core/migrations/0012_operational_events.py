from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("core", "0011_operational_records"),
    ]

    operations = [
        migrations.AlterField(
            model_name="operationalrecord",
            name="module",
            field=models.CharField(
                choices=[
                    ("library", "Library"),
                    ("transport", "Transport"),
                    ("facilities", "Facilities"),
                    ("hr", "Human resources"),
                    ("inventory", "Inventory"),
                    ("procurement", "Procurement"),
                    ("visitors", "Visitors"),
                    ("events", "Events"),
                ],
                max_length=20,
            ),
        ),
    ]
