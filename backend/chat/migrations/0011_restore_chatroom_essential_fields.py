# Restore essential ChatRoom fields that were removed in 0003b
# These fields are required by tests and existing data operations

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("chat", "0010_remove_chatroom_chat_type_enrollment_idx_and_more"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        # Restore name field - required for ChatRoom identification
        migrations.AddField(
            model_name="chatroom",
            name="name",
            field=models.CharField(
                default="Direct Message",
                max_length=200,
                verbose_name="Название",
            ),
        ),
        # Note: created_by is NOT removed in 0003b, so we don't restore it here
    ]
