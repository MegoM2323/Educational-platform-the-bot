# Generated migration to verify chatroom active index state

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("chat", "0016_add_chatparticipant_indices"),
    ]

    operations = [
        migrations.AddIndex(
            model_name='chatroom',
            index=models.Index(fields=['is_active', '-updated_at'], name='idx_chatroom_active_updated'),
        ),
    ]
