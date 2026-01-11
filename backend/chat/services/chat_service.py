import logging

from chat.services.chat_room_service import ChatRoomService
from chat.services.contacts_service import (
    _batch_check_parent,
    _batch_check_student,
    _batch_check_teacher,
    _batch_check_tutor,
)
from chat.services.message_service import MessageService
from chat.services.metrics_service import ChatMetricsService

logger = logging.getLogger("chat")


class ChatService:
    """Legacy service for backward compatibility - delegates to specialized services"""

    @staticmethod
    def track_metric(name: str, duration_ms: float) -> None:
        """Track performance metric [DELEGATED to ChatMetricsService]"""
        return ChatMetricsService.track_metric(name, duration_ms)

    @staticmethod
    def get_user_chats(user, page=1, page_size=20):
        """Get all user chats [DELEGATED to ChatRoomService]"""
        return ChatRoomService.get_user_chats(user, page, page_size)

    @staticmethod
    def can_access_chat(user, chat_room) -> bool:
        """Check chat access [DELEGATED to ChatRoomService]"""
        return ChatRoomService.can_access_chat(user, chat_room)

    @staticmethod
    def get_chat_or_404(chat_id, user):
        """Get chat with access verification [DELEGATED to ChatRoomService]"""
        return ChatRoomService.get_chat_or_404(chat_id, user)

    @staticmethod
    def get_or_create_direct_chat(user1, user2):
        """Get or create direct chat [DELEGATED to ChatRoomService]"""
        return ChatRoomService.get_or_create_direct_chat(user1, user2)

    @staticmethod
    def mark_messages_as_read(user, chat_room):
        """Mark messages as read [DELEGATED to MessageService]"""
        return MessageService.mark_messages_as_read(user, chat_room)

    @staticmethod
    def get_unread_count(user, chat_room) -> int:
        """Get unread message count [DELEGATED to MessageService]"""
        return MessageService.get_unread_count(user, chat_room)

    @staticmethod
    def get_chat_messages(chat_room, limit: int = 50, before_id=None):
        """Get chat messages [DELEGATED to MessageService]"""
        return MessageService.get_chat_messages(chat_room, limit, before_id)

    @staticmethod
    def create_message(user, chat_room, content: str, message_type: str = "text"):
        """Create message [DELEGATED to MessageService]"""
        return MessageService.create_message(user, chat_room, content, message_type)

    @staticmethod
    def update_message(user, message):
        """Update message [DELEGATED to MessageService]"""
        return MessageService.update_message(user, message)

    @staticmethod
    def delete_message(user, message):
        """Delete message [DELEGATED to MessageService]"""
        return MessageService.delete_message(user, message)

    @staticmethod
    def get_last_message(chat_room):
        """Get last message [DELEGATED to MessageService]"""
        return MessageService.get_last_message(chat_room)

    @staticmethod
    def batch_get_accessible_contacts(user) -> dict:
        """Get accessible contacts [DELEGATED to ChatRoomService]"""
        return ChatRoomService.batch_get_accessible_contacts(user)


__all__ = [
    "ChatService",
    "ChatRoomService",
    "MessageService",
    "ChatMetricsService",
    "_batch_check_student",
    "_batch_check_teacher",
    "_batch_check_tutor",
    "_batch_check_parent",
]
