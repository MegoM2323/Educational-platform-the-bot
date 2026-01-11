import logging
import time
from typing import Optional

from chat.models import ChatParticipant, ChatRoom, Message
from chat.services.metrics_service import ChatMetricsService
from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import QuerySet
from django.utils import timezone
from rest_framework.exceptions import PermissionDenied, ValidationError

User = get_user_model()
logger = logging.getLogger("chat")


class MessageService:
    """Управление сообщениями (создание, редактирование, удаление)"""

    @staticmethod
    def get_chat_messages(
        chat_room, limit: int = 50, before_id: Optional[int] = None
    ) -> QuerySet:
        """
        Получить сообщения чата с cursor-based pagination.

        Args:
            chat_room: ChatRoom instance
            limit: количество сообщений
            before_id: ID сообщения (возвращать сообщения ПЕРЕД этим)

        Returns:
            QuerySet сообщений, отсортированных по created_at DESC
        """
        queryset = (
            Message.objects.filter(room=chat_room, is_deleted=False)
            .select_related("sender")
            .order_by("-created_at")
        )

        if before_id is not None:
            if not isinstance(before_id, int) or before_id <= 0:
                logger.warning(
                    f"Invalid before_id: {before_id} (type: {type(before_id).__name__})"
                )
                raise ValidationError({"before_id": "Must be a positive integer"})

            try:
                before_message = Message.objects.get(
                    id=before_id, room=chat_room, is_deleted=False
                )
                queryset = queryset.filter(created_at__lt=before_message.created_at)
            except Message.DoesNotExist:
                logger.warning(
                    f"Message with id {before_id} not found in chat {chat_room.id}"
                )
                return Message.objects.none()

        return queryset[:limit]

    @staticmethod
    def create_message(
        user, chat_room: ChatRoom, content: str, message_type: str = "text"
    ) -> Message:
        """
        Создать новое сообщение.

        Args:
            user: автор сообщения
            chat_room: ChatRoom instance
            content: текст сообщения
            message_type: тип (text, image, file, system)

        Returns:
            Message instance
        """
        start = time.time()
        try:
            with transaction.atomic():
                message = Message.objects.create(
                    room=chat_room,
                    sender=user,
                    content=content,
                    message_type=message_type,
                )

                chat_room.updated_at = timezone.now()
                chat_room.save(update_fields=["updated_at"])

            logger.info(
                f"Created message {message.id} in chat {chat_room.id} by user {user.id}"
            )
            return message
        finally:
            duration = (time.time() - start) * 1000
            ChatMetricsService.track_metric("message.create", duration)

    @staticmethod
    def update_message(user, message: Message) -> Message:
        """
        Отредактировать сообщение (только автор).

        Args:
            user: текущий пользователь
            message: Message instance с новым content

        Returns:
            Message instance

        Raises:
            PermissionDenied: если не автор сообщения
        """
        if message.sender_id != user.id:
            raise PermissionDenied("Only author can edit message")

        with transaction.atomic():
            message.is_edited = True
            message.save(update_fields=["content", "is_edited", "updated_at"])

        logger.info(f"Edited message {message.id} by user {user.id}")
        return message

    @staticmethod
    def delete_message(user, message: Message) -> Message:
        """
        Удалить сообщение (soft delete, только автор или админ).

        Args:
            user: текущий пользователь
            message: Message instance

        Returns:
            Message instance

        Raises:
            PermissionDenied: если не автор и не админ
        """
        if message.sender_id != user.id and not user.is_staff:
            raise PermissionDenied("Only author or admin can delete message")

        with transaction.atomic():
            message.is_deleted = True
            message.deleted_at = timezone.now()
            message.save(update_fields=["is_deleted", "deleted_at"])

        logger.info(f"Deleted message {message.id} by user {user.id}")
        return message

    @staticmethod
    def get_last_message(chat_room) -> Optional[Message]:
        """
        Получить последнее сообщение в чате.

        Args:
            chat_room: ChatRoom instance

        Returns:
            Message instance или None если нет сообщений
        """
        return (
            Message.objects.filter(room=chat_room, is_deleted=False)
            .order_by("-created_at")
            .first()
        )

    @staticmethod
    def mark_messages_as_read(user, chat_room: ChatRoom) -> None:
        """
        Отметить все сообщения как прочитанные.

        Args:
            user: User instance
            chat_room: ChatRoom instance

        Updates ChatParticipant.last_read_at = now()
        """
        with transaction.atomic():
            participant, created = ChatParticipant.objects.get_or_create(
                room=chat_room, user=user
            )
            participant.last_read_at = timezone.now()
            participant.save(update_fields=["last_read_at"])

        logger.info(
            f"Marked messages as read for user {user.id} in chat {chat_room.id}"
        )

    @staticmethod
    def get_unread_count(user, chat_room) -> int:
        """
        Получить количество непрочитанных сообщений для пользователя в чате.

        Args:
            user: User instance
            chat_room: ChatRoom instance

        Returns:
            количество непрочитанных сообщений
        """
        try:
            participant = ChatParticipant.objects.get(room=chat_room, user=user)
        except ChatParticipant.DoesNotExist:
            return 0

        if not participant.last_read_at:
            return (
                Message.objects.filter(room=chat_room, is_deleted=False)
                .exclude(sender=user)
                .count()
            )

        return (
            Message.objects.filter(
                room=chat_room,
                is_deleted=False,
                created_at__gt=participant.last_read_at,
            )
            .exclude(sender=user)
            .count()
        )
