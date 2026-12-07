from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ("institute_ops", "0003_libraryloan_renewal_count_libraryloan_renewed_at"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name="librarycopy",
            name="last_verified_on",
            field=models.DateField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="librarycopy",
            name="verified_by",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL, related_name="+", to=settings.AUTH_USER_MODEL),
        ),
    ]
