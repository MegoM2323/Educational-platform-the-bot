from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('chat', '0014_add_chat_blocked_user'),
    ]

    operations = [
        migrations.RunSQL(
            sql="""
                DO $$
                BEGIN
                    IF NOT EXISTS (
                        SELECT 1 FROM pg_indexes WHERE indexname = 'idx_message_room_sender'
                    ) THEN
                        CREATE INDEX idx_message_room_sender ON chat_message (room_id, sender_id);
                    END IF;
                END $$;
            """,
            reverse_sql=migrations.RunSQL.noop,
        ),
    ]
