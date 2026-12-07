from django.db import migrations, models
from django.db.models import Q


class Migration(migrations.Migration):

    dependencies = [
        ("institute_ops", "0006_librarycopy_status_reserved_and_more"),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name="libraryreservation",
            name="ops_library_one_pending_reservation",
        ),
        migrations.AddConstraint(
            model_name="libraryreservation",
            constraint=models.UniqueConstraint(
                fields=("book", "student"),
                condition=Q(status__in=["pending", "ready"]),
                name="ops_library_one_active_reservation",
            ),
        ),
    ]
