import json
import logging

logger = logging.getLogger("chat.websocket")


class EventBroadcaster:
    """Broadcast events to WebSocket clients"""

    @staticmethod
    async def message(consumer, event):
        """Broadcast new message to client

        Args:
            consumer: ChatConsumer instance
            event: Dict with message_id, sender_id, sender_name, content, created_at, is_edited
        """
        await consumer.send(
            text_data=json.dumps(
                {
                    "type": "message_new",
                    "data": {
                        "message_id": event.get("message_id"),
                        "sender_id": event.get("sender_id"),
                        "sender_name": event.get("sender_name"),
                        "content": event.get("content"),
                        "created_at": event.get("created_at"),
                        "is_edited": event.get("is_edited"),
                    },
                }
            )
        )

    @staticmethod
    async def message_deleted(consumer, event):
        """Broadcast message deletion to client

        Args:
            consumer: ChatConsumer instance
            event: Dict with message_id
        """
        await consumer.send(
            text_data=json.dumps(
                {
                    "type": "message_deleted",
                    "data": {"message_id": event.get("message_id")},
                }
            )
        )

    @staticmethod
    async def message_edited(consumer, event):
        """Broadcast message edit to client

        Args:
            consumer: ChatConsumer instance
            event: Dict with message_id, content, edited_at
        """
        await consumer.send(
            text_data=json.dumps(
                {
                    "type": "message_edited",
                    "data": {
                        "message_id": event.get("message_id"),
                        "content": event.get("content"),
                        "edited_at": event.get("edited_at"),
                    },
                }
            )
        )

    @staticmethod
    async def user_typing(consumer, event):
        """Broadcast typing indicator to client

        Args:
            consumer: ChatConsumer instance
            event: Dict with user_id, username, is_typing
        """
        await consumer.send(
            text_data=json.dumps(
                {
                    "type": "user_typing",
                    "data": {
                        "user_id": event.get("user_id"),
                        "username": event.get("username"),
                        "is_typing": event.get("is_typing"),
                    },
                }
            )
        )

    @staticmethod
    async def user_joined(consumer, event):
        """Broadcast user join to client

        Args:
            consumer: ChatConsumer instance
            event: Dict with user_id, username
        """
        await consumer.send(
            text_data=json.dumps(
                {
                    "type": "user_joined",
                    "data": {
                        "user_id": event.get("user_id"),
                        "username": event.get("username"),
                    },
                }
            )
        )

    @staticmethod
    async def user_left(consumer, event):
        """Broadcast user disconnect to client

        Args:
            consumer: ChatConsumer instance
            event: Dict with user_id
        """
        await consumer.send(
            text_data=json.dumps(
                {"type": "user_left", "data": {"user_id": event.get("user_id")}}
            )
        )

    @staticmethod
    async def messages_read(consumer, event):
        """Broadcast read event to client

        Args:
            consumer: ChatConsumer instance
            event: Dict with user_id
        """
        await consumer.send(
            text_data=json.dumps(
                {"type": "messages_read", "data": {"user_id": event.get("user_id")}}
            )
        )
