from django.conf import settings
from django.db import models
from django.utils.functional import cached_property


class ChatBlockedUser(models.Model):
    blocker = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="blocked_users",
    )
    blocked_user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="blocked_by_users",
    )
    blocked_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = [("blocker", "blocked_user")]
        indexes = [
            models.Index(fields=["blocker"], name="idx_chat_blocked_user_blocker"),
            models.Index(fields=["blocked_user"], name="idx_chat_blocked_user_blocked"),
        ]

    def __str__(self):
        return f"{self.blocker} blocked {self.blocked_user}"


class ChatRoom(models.Model):
    class Type(models.TextChoices):
        DIRECT = "direct", "Личный чат"
        GROUP = "group", "Групповой чат"
        SUPPORT = "support", "Поддержка"
        CLASS = "class", "Класс"
        FORUM_TUTOR = "forum_tutor", "Форум с тьютором"

    CHAT_TYPE_CHOICES = [
        ("direct", "Личный чат"),
        ("group", "Групповой чат"),
        ("support", "Поддержка"),
        ("class", "Класс"),
        ("forum_tutor", "Форум с тьютором"),
    ]

    name = models.CharField(
        max_length=200, default="Direct Message", verbose_name="Название"
    )
    description = models.TextField(blank=True, default="", verbose_name="Описание")
    type = models.CharField(
        max_length=20,
        choices=CHAT_TYPE_CHOICES,
        default="direct",
        verbose_name="Тип",
    )
    auto_delete_days = models.IntegerField(
        default=0,
        help_text="Количество дней до автоматического удаления сообщений (0 = отключено)",
        verbose_name="Дни до автоудаления",
    )
    enrollment_id = models.BigIntegerField(
        blank=True,
        null=True,
        default=None,
        help_text="ID зачисления студента на предмет (для forum_subject типа)",
        verbose_name="ID Зачисления на предмет",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="created_rooms",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    is_active = models.BooleanField(default=True, verbose_name="Активен")

    class Meta:
        verbose_name = "Чат-комната"
        verbose_name_plural = "Чат-комнаты"
        ordering = ["-updated_at"]
        indexes = [
            models.Index(fields=["-updated_at"], name="idx_chat_room_updated"),
            models.Index(fields=["is_active"], name="idx_chat_room_active"),
        ]

    def __str__(self):
        return f"Chat {self.id}"

    @cached_property
    def is_direct_chat(self) -> bool:
        """Check if chat is direct (exactly 2 participants)."""
        return self.participants.count() == 2

    @cached_property
    def is_group_chat(self) -> bool:
        """Check if chat is group (3 or more participants)."""
        return self.participants.count() >= 3


class ChatParticipant(models.Model):
    room = models.ForeignKey(
        ChatRoom, on_delete=models.CASCADE, related_name="participants"
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="chat_participations",
    )
    joined_at = models.DateTimeField(auto_now_add=True)
    last_read_at = models.DateTimeField(null=True, blank=True)
    is_muted = models.BooleanField(default=False, verbose_name="Заглушен")
    is_admin = models.BooleanField(default=False, verbose_name="Администратор чата")

    class Meta:
        verbose_name = "Участник чата"
        verbose_name_plural = "Участники чата"
        unique_together = [("room", "user")]
        indexes = [
            models.Index(
                fields=["user", "room"], name="idx_chat_participant_user_room"
            ),
            models.Index(fields=["room"], name="idx_chat_participant_room"),
            models.Index(fields=["last_read_at"], name="idx_chatparticipant_last_read"),
        ]

    def __str__(self):
        return f"{self.user.username} in {self.room.id}"


class Message(models.Model):
    MESSAGE_TYPE_CHOICES = [
        ("text", "Текст"),
        ("image", "Изображение"),
        ("file", "Файл"),
        ("system", "Системное"),
    ]

    room = models.ForeignKey(
        ChatRoom, on_delete=models.CASCADE, related_name="messages"
    )
    sender = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="messages",
    )
    content = models.TextField(db_index=True)
    message_type = models.CharField(
        max_length=20,
        choices=MESSAGE_TYPE_CHOICES,
        default="text",
        verbose_name="Тип сообщения",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    is_edited = models.BooleanField(default=False)
    is_deleted = models.BooleanField(default=False)
    deleted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = "Сообщение"
        verbose_name_plural = "Сообщения"
        ordering = ["created_at"]
        indexes = [
            models.Index(
                fields=["room", "created_at"], name="idx_message_room_created"
            ),
            models.Index(
                fields=["room", "is_deleted"], name="idx_message_room_deleted"
            ),
            models.Index(fields=["room", "sender"], name="idx_message_room_sender"),
        ]

    def __str__(self):
        sender_name = self.sender.username if self.sender else "(Deleted User)"
        return f"Message {self.id} by {sender_name}"
