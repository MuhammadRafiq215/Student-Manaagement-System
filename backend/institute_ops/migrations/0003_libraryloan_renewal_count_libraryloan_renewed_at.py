from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("institute_ops", "0002_visitorprofile_anonymised_at_and_more"),
    ]

    operations = [
        migrations.AddField(
            model_name="libraryloan",
            name="renewal_count",
            field=models.PositiveSmallIntegerField(default=0),
        ),
        migrations.AddField(
            model_name="libraryloan",
            name="renewed_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
    ]
