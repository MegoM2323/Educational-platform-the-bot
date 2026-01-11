# Generated migration - GROUP 2: Models Synchronization
# Synchronizes models.py with chat app database schema

import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("chat", "0003a_chatroom_auto_delete_days"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        # T_MOD1: Clean ChatRoom model - remove extra fields that are not in models.py
        # Note: description, type, created_by ARE in models.py, so we don't remove them
        # Only remove fields that don't exist in current models.py
        migrations.RemoveField(
            model_name="chatroom",
            name="name",
        ),
        migrations.RemoveField(
            model_name="chatroom",
            name="participants",
        ),
        # T_MOD2: Fix Message.sender from CASCADE to SET_NULL
        migrations.AlterField(
            model_name="message",
            name="sender",
            field=models.ForeignKey(
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="messages",
                to=settings.AUTH_USER_MODEL,
                help_text="User who sent message (SET_NULL if deleted)",
            ),
        ),
        # T_MOD3: Add indexes to Message and ChatParticipant
        migrations.AddIndex(
            model_name="chatparticipant",
            index=models.Index(
                fields=["last_read_at"], name="idx_chatparticipant_last_read"
            ),
        ),
        # T_MOD4: ChatParticipant cleanup - remove is_admin field
        migrations.RemoveField(
            model_name="chatparticipant",
            name="is_admin",
        ),
        # T_MOD5: Remove message.thread field BEFORE deleting MessageThread model
        migrations.RemoveField(
            model_name="message",
            name="thread",
        ),
        # T_MOD6: Delete orphan models - MessageRead and MessageThread
        migrations.DeleteModel(
            name="MessageRead",
        ),
        migrations.DeleteModel(
            name="MessageThread",
        ),
    ]
