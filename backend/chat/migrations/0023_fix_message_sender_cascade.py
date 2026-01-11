# Migration to verify Message.sender SET_NULL behavior
# This migration documents that Message.sender uses on_delete=SET_NULL
# so user deletion does NOT cascade delete messages, but sets sender to NULL

from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ("chat", "0011_restore_chatroom_essential_fields"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        # Verify Message.sender field uses SET_NULL
        # When a user is deleted, their messages remain with sender=NULL
        # This allows audit trail preservation while handling user deletion
        migrations.AlterField(
            model_name='message',
            name='sender',
            field=models.ForeignKey(
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name='messages',
                to=settings.AUTH_USER_MODEL,
            ),
        ),
    ]
