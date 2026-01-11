import json
import logging

from chat.broadcast import EventBroadcaster
from chat.errors import ErrorHandler
from chat.operations import ChatOperations
from chat.serializers import MESSAGE_MAX_LENGTH

logger = logging.getLogger("chat.websocket")


class MessageHandler:
    """Handle message operations (send, edit, delete, typing, read)"""

    @staticmethod
    async def handle_send(consumer, data):
        """Handle message send

        Args:
            consumer: ChatConsumer instance
            data: Dict with 'content' key
        """
        content = data.get("content", "").strip()

        if not content:
            await ErrorHandler.send_to_client(
                consumer, "Message content cannot be empty"
            )
            return

        if len(content) > MESSAGE_MAX_LENGTH:
            await ErrorHandler.send_to_client(
                consumer, f"Message is too long (max {MESSAGE_MAX_LENGTH} chars)"
            )
            return

        message = await ChatOperations.create_message(
            consumer.user, consumer.room_id, content
        )

        if not message:
            await ErrorHandler.send_to_client(consumer, "Failed to create message")
            return

        try:
            await consumer.channel_layer.group_send(
                consumer.room_group_name,
                {
                    "type": "chat_message",
                    "message_id": message["id"],
                    "sender_id": message["sender_id"],
                    "sender_name": message["sender_name"],
                    "content": message["content"],
                    "created_at": message["created_at"],
                    "is_edited": False,
                },
            )
            logger.debug(
                f"[broadcast_success] message_id={message['id']} room={consumer.room_id}"
            )

            await consumer.send(
                text_data=json.dumps(
                    {
                        "type": "message_delivered",
                        "message_id": message["id"],
                        "delivered_at": message["created_at"],
                    }
                )
            )
        except Exception as e:
            await ErrorHandler.broadcast_error(
                consumer,
                e,
                "chat_message",
                {
                    "room_id": consumer.room_id,
                    "user_id": consumer.user.id,
                    "message_id": message["id"],
                },
            )
            logger.error(
                f"[broadcast_failed] message_id={message['id']} error={str(e)}"
            )

    @staticmethod
    async def handle_delete(consumer, data):
        """Handle message delete

        Args:
            consumer: ChatConsumer instance
            data: Dict with 'message_id' key
        """
        message_id = data.get("message_id")

        if not message_id:
            await ErrorHandler.send_to_client(consumer, "message_id is required")
            return

        success = await ChatOperations.delete_message(
            consumer.user, consumer.room_id, message_id
        )

        if not success:
            await ErrorHandler.send_to_client(
                consumer, "Failed to delete message or access denied"
            )
            return

        try:
            await consumer.channel_layer.group_send(
                consumer.room_group_name,
                {
                    "type": "message_deleted",
                    "message_id": message_id,
                },
            )
            logger.debug(
                f"[delete_broadcast_success] message_id={message_id} room={consumer.room_id}"
            )

            await consumer.send(
                text_data=json.dumps(
                    {
                        "type": "message_deleted_ack",
                        "message_id": message_id,
                    }
                )
            )
        except Exception as e:
            await ErrorHandler.broadcast_error(
                consumer,
                e,
                "message_deleted",
                {
                    "room_id": consumer.room_id,
                    "user_id": consumer.user.id,
                    "message_id": message_id,
                },
            )
            logger.error(
                f"[delete_broadcast_failed] message_id={message_id} error={str(e)}"
            )

    @staticmethod
    async def handle_edit(consumer, data):
        """Handle message edit

        Args:
            consumer: ChatConsumer instance
            data: Dict with 'message_id' and 'content' keys
        """
        message_id = data.get("message_id")
        content = data.get("content", "").strip()

        if not message_id:
            await ErrorHandler.send_to_client(consumer, "message_id is required")
            return

        if not content:
            await ErrorHandler.send_to_client(consumer, "New content cannot be empty")
            return

        if len(content) > MESSAGE_MAX_LENGTH:
            await ErrorHandler.send_to_client(
                consumer, f"Message is too long (max {MESSAGE_MAX_LENGTH} chars)"
            )
            return

        message = await ChatOperations.update_message(
            consumer.user, consumer.room_id, message_id, content
        )

        if not message:
            await ErrorHandler.send_to_client(
                consumer, "Failed to edit message or access denied"
            )
            return

        try:
            await consumer.channel_layer.group_send(
                consumer.room_group_name,
                {
                    "type": "message_edited",
                    "message_id": message_id,
                    "content": content,
                    "edited_at": message.get("updated_at"),
                },
            )
            logger.debug(
                f"[edit_broadcast_success] message_id={message_id} room={consumer.room_id}"
            )

            await consumer.send(
                text_data=json.dumps(
                    {
                        "type": "message_edited_ack",
                        "message_id": message_id,
                        "edited_at": message.get("updated_at"),
                    }
                )
            )
        except Exception as e:
            await ErrorHandler.broadcast_error(
                consumer,
                e,
                "message_edited",
                {
                    "room_id": consumer.room_id,
                    "user_id": consumer.user.id,
                    "message_id": message_id,
                    "content_length": len(content),
                },
            )
            logger.error(
                f"[edit_broadcast_failed] message_id={message_id} error={str(e)}"
            )

    @staticmethod
    async def handle_typing(consumer, data):
        """Handle typing indicator

        Args:
            consumer: ChatConsumer instance
            data: Dict with 'is_typing' key
        """
        is_typing = data.get("is_typing", False)
        user_id = consumer.user.id

        try:
            await consumer.channel_layer.group_send(
                consumer.room_group_name,
                {
                    "type": "user_typing",
                    "user_id": user_id,
                    "username": consumer.user.get_full_name() or consumer.user.username,
                    "is_typing": is_typing,
                },
            )
        except Exception as e:
            await ErrorHandler.broadcast_error(
                consumer,
                e,
                "user_typing",
                {
                    "room_id": consumer.room_id,
                    "user_id": user_id,
                    "is_typing": is_typing,
                },
            )

    @staticmethod
    async def handle_read(consumer):
        """Handle read event (mark messages as read)

        Args:
            consumer: ChatConsumer instance
        """
        await ChatOperations.mark_as_read(consumer.user, consumer.room_id)

        user_id = consumer.user.id
        try:
            await consumer.channel_layer.group_send(
                consumer.room_group_name,
                {
                    "type": "messages_read",
                    "user_id": user_id,
                },
            )
        except Exception as e:
            await ErrorHandler.broadcast_error(
                consumer,
                e,
                "messages_read",
                {
                    "room_id": consumer.room_id,
                    "user_id": user_id,
                },
            )
