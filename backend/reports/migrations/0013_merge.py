# Generated merge migration to resolve report migration branches

from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ("reports", "0009_add_template_system_enhancements"),
        ("reports", "0012_add_custom_report_models"),
    ]

    operations = []
