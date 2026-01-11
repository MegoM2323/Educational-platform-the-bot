from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('chat', '0014_add_chat_blocked_user'),
    ]

    operations = [
        migrations.AddIndex(
            model_name='message',
            index=models.Index(fields=['room', 'sender'], name='idx_message_room_sender'),
        ),
    ]
