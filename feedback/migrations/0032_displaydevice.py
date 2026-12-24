import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("feedback", "0031_cleaningaudit_scheduled_for_auditplan_and_more")]
    operations = [
        migrations.CreateModel(
            name="DisplayDevice",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=64)),
                ("code_hash", models.CharField(max_length=64, unique=True, null=True)),
                ("token", models.UUIDField(unique=True, null=True)),
                ("expires", models.DateTimeField()),
                ("last_seen", models.DateTimeField(null=True)),
                ("revoked", models.BooleanField(default=False)),
                ("hospital", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, to="feedback.hospital")),
                ("location", models.ForeignKey(null=True, on_delete=django.db.models.deletion.PROTECT, to="feedback.location")),
            ],
        ),
    ]
