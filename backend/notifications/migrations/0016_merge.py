# Generated merge migration to resolve notification dependency branches

from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ("notifications", "0012_add_notification_preferences"),
        ("notifications", "0015_notificationclick"),
    ]

    operations = []
