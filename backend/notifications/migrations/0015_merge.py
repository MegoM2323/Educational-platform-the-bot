# Generated merge migration to resolve notification dependency branches

from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ("notifications", "0011_add_unsubscribe_tracking"),
        ("notifications", "0014_notificationclick"),
    ]

    operations = []
