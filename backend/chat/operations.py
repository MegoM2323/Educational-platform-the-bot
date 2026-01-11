import logging

from channels.db import database_sync_to_async
from chat.models import ChatRoom, Message
from chat.services.chat_service import ChatService

logger = logging.getLogger("chat.websocket")


class ChatOperations:
    """Database operations for chat functionality"""

    @staticmethod
    @database_sync_to_async
    def check_access(user, room_id):
        """Verify user can access chat room

        Args:
            user: User instance
            room_id: ChatRoom id

        Returns:
            bool: True if user has access, False otherwise
        """
        try:
            chat = ChatRoom.objects.get(id=room_id, is_active=True)
            return ChatService.can_access_chat(user, chat)
        except ChatRoom.DoesNotExist:
            return False

    @staticmethod
    @database_sync_to_async
    def create_message(user, room_id, content):
        """Create message in database

        Args:
            user: Sender user instance
            room_id: ChatRoom id
            content: Message text

        Returns:
            dict: Message data with id, sender_id, sender_name, content, created_at
            None: If creation failed
        """
        try:
            chat = ChatRoom.objects.get(id=room_id, is_active=True)
            message = ChatService.create_message(user, chat, content, message_type="text")
            return {
                "id": message.id,
                "sender_id": message.sender_id,
                "sender_name": message.sender.get_full_name() or message.sender.username,
                "content": message.content,
                "created_at": message.created_at.isoformat(),
            }
        except Exception as e:
            logger.error(f"Failed to create message: {e}")
            return None

    @staticmethod
    @database_sync_to_async
    def delete_message(user, room_id, message_id):
        """Delete message (soft delete)

        Args:
            user: User attempting deletion
            room_id: ChatRoom id
            message_id: Message id

        Returns:
            bool: True if deleted, False if not found or no permission
        """
        try:
            message = Message.objects.get(id=message_id, room_id=room_id)
            if message.sender_id != user.id and not user.is_staff:
                return False
            ChatService.delete_message(user, message)
            return True
        except Message.DoesNotExist:
            return False
        except Exception as e:
            logger.error(f"Failed to delete message: {e}")
            return False

    @staticmethod
    @database_sync_to_async
    def update_message(user, room_id, message_id, content):
        """Update message content

        Args:
            user: User attempting update
            room_id: ChatRoom id
            message_id: Message id
            content: New message text

        Returns:
            dict: Updated message data with id, content, updated_at
            None: If update failed or no permission
        """
        try:
            message = Message.objects.get(id=message_id, room_id=room_id)
            if message.sender_id != user.id:
                return None
            message.content = content
            message = ChatService.update_message(user, message)
            return {
                "id": message.id,
                "content": message.content,
                "updated_at": message.updated_at.isoformat(),
            }
        except Message.DoesNotExist:
            return None
        except Exception as e:
            logger.error(f"Failed to update message: {e}")
            return None

    @staticmethod
    @database_sync_to_async
    def mark_as_read(user, room_id):
        """Mark all messages in room as read

        Args:
            user: User marking as read
            room_id: ChatRoom id

        Returns:
            bool: True if successful, False otherwise
        """
        try:
            chat = ChatRoom.objects.get(id=room_id, is_active=True)
            ChatService.mark_messages_as_read(user, chat)
            return True
        except Exception as e:
            logger.error(f"Failed to mark as read: {e}")
            return False
