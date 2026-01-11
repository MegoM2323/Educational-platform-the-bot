# Generated migration to ensure proper chat participant indices

from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("chat", "0015_alter_message_content"),
    ]

    operations = [
        migrations.AddIndex(
            model_name='chatparticipant',
            index=models.Index(fields=['joined_at'], name='idx_chatparticipant_joined'),
        ),
    ]
