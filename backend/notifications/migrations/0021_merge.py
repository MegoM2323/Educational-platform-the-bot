# Merge migration to resolve parallel notification branch dependencies

from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ("notifications", "0011_add_unsubscribe_tracking"),
        ("notifications", "0020_alter_broadcast_error_log"),
    ]

    operations = []
