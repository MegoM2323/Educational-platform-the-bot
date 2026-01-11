from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("chat", "0024_remove_chatroom_chat_type_enrollment_idx_and_more"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="ChatBlockedUser",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                (
                    "blocked_at",
                    models.DateTimeField(
                        auto_now_add=True,
                    ),
                ),
                (
                    "blocked_user",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="blocked_by_users",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "blocker",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="blocked_users",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
        ),
        migrations.AddConstraint(
            model_name="chatblockeduser",
            constraint=models.UniqueConstraint(
                fields=["blocker", "blocked_user"],
                name="unique_blocker_blocked",
            ),
        ),
        migrations.AddIndex(
            model_name="chatblockeduser",
            index=models.Index(
                fields=["blocker"],
                name="idx_chat_blocked_user_blocker",
            ),
        ),
        migrations.AddIndex(
            model_name="chatblockeduser",
            index=models.Index(
                fields=["blocked_user"],
                name="idx_chat_blocked_user_blocked",
            ),
        ),
    ]
