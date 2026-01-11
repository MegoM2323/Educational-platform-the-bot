from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("chat", "0013_remove_chatroom_chat_type_enrollment_idx_and_more"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.RunSQL(
            sql="""
                DO $$
                BEGIN
                    IF NOT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_name = 'chat_chatblockeduser') THEN
                        CREATE TABLE chat_chatblockeduser (
                            id bigserial PRIMARY KEY,
                            blocked_at timestamp with time zone NOT NULL DEFAULT CURRENT_TIMESTAMP,
                            blocked_user_id bigint NOT NULL REFERENCES auth_user(id) ON DELETE CASCADE,
                            blocker_id bigint NOT NULL REFERENCES auth_user(id) ON DELETE CASCADE,
                            CONSTRAINT unique_blocker_blocked UNIQUE (blocker_id, blocked_user_id)
                        );
                        CREATE INDEX idx_chat_blocked_user_blocker ON chat_chatblockeduser (blocker_id);
                        CREATE INDEX idx_chat_blocked_user_blocked ON chat_chatblockeduser (blocked_user_id);
                    END IF;
                END $$;
            """,
            reverse_sql=migrations.RunSQL.noop,
        ),
    ]
