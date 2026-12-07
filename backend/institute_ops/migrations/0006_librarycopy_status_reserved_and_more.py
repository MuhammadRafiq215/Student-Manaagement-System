import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("institute_ops", "0005_purchaserequest_submitted_by_and_more"),
    ]

    operations = [
        migrations.AlterField(
            model_name="librarycopy",
            name="status",
            field=models.CharField(
                choices=[
                    ("available", "Available"),
                    ("reserved", "Reserved"),
                    ("on_loan", "On loan"),
                    ("repair", "Under repair"),
                    ("lost", "Lost"),
                    ("withdrawn", "Withdrawn"),
                ],
                default="available",
                max_length=16,
            ),
        ),
        migrations.AlterField(
            model_name="libraryreservation",
            name="status",
            field=models.CharField(
                choices=[
                    ("pending", "Pending"),
                    ("ready", "Ready for collection"),
                    ("fulfilled", "Fulfilled"),
                    ("cancelled", "Cancelled"),
                    ("expired", "Expired"),
                ],
                default="pending",
                max_length=12,
            ),
        ),
        migrations.AddField(
            model_name="libraryreservation",
            name="copy",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="reservations",
                to="institute_ops.librarycopy",
            ),
        ),
    ]
