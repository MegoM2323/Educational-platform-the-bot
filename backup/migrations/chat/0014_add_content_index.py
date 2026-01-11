# Generated migration to add missing content index

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("chat", "0013_remove_messagethread_created_by_and_more"),
    ]

    operations = [
        migrations.AddIndex(
            model_name='message',
            index=models.Index(fields=['sender'], name='idx_message_sender'),
        ),
    ]
