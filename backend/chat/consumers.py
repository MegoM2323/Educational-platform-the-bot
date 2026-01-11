import asyncio
import json
import logging

from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncWebsocketConsumer
from chat.models import ChatRoom, Message
from chat.serializers import MESSAGE_MAX_LENGTH
from chat.services.chat_service import ChatService
from chat.signals import register_consumer, unregister_consumer
from django.contrib.auth import get_user_model
from django.utils import timezone

User = get_user_model()
logger = logging.getLogger("chat.websocket")


class ChatConsumer(AsyncWebsocketConsumer):
    """
    WebSocket Consumer для real-time чатов.

    URL: ws://host/ws/chat/<room_id>/

    Events:
    - message_send: {"type": "message_send", "content": "text"}
    - message_delete: {"type": "message_delete", "message_id": 123}
    - message_edit: {"type": "message_edit", "message_id": 123, "content": "new text"}
    - typing: {"type": "typing", "is_typing": true}
    - read: {"type": "read"} - отметить как прочитанное
    """

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._disconnected = False
        self._access_checked = False
        self._heartbeat_task = None
        self._heartbeat_failures = 0

    def _get_user_id(self):
        """Safe user_id extraction for logging"""
        return self.user.id if hasattr(self, "user") and self.user else "unknown"

    async def _send_heartbeat(self):
        """Периодический ping для detection stale connections"""
        failures = 0
        while not self._disconnected:
            try:
                await asyncio.sleep(30)
                if self._disconnected:
                    break
                await self.send_json(
                    {
                        "type": "heartbeat",
                        "timestamp": timezone.now().isoformat(),
                    }
                )
                failures = 0
            except asyncio.CancelledError:
                user_id = self._get_user_id()
                logger.debug(f"Heartbeat task cancelled for user {user_id}")
                break
            except Exception as e:
                failures += 1
                self._heartbeat_failures = failures
                user_id = self._get_user_id()
                if failures >= 3:
                    logger.warning(
                        f"Heartbeat failed {failures} times for user {user_id}, "
                        f"closing connection"
                    )
                    try:
                        await self.close()
                    except Exception as close_error:
                        logger.warning(
                            f"Error closing connection after heartbeat failure: {close_error} (user={user_id})"
                        )
                    break
                logger.warning(f"Heartbeat failed (attempt {failures}/3) for user {user_id}: {e}")

    async def _broadcast_error_handler(self, error: Exception, broadcast_type: str, context: dict):
        """Handle and log channel layer broadcast errors with full context.

        Args:
            error: Exception from group_send()
            broadcast_type: Type of broadcast (e.g., "chat_message", "user_joined")
            context: Dict with structured data (room_id, user_id, message_id, etc)
        """
        logger.error(
            f"Failed to broadcast {broadcast_type} to group {self.room_group_name}",
            extra={
                "broadcast_type": broadcast_type,
                "error_type": type(error).__name__,
                **context,
            },
            exc_info=True,
        )

        try:
            await self.send_json(
                {
                    "type": "error",
                    "message": "Failed to deliver message",
                    "error_code": "DELIVERY_FAILED",
                }
            )
        except Exception as send_error:
            logger.warning(f"Failed to send error notification to client: {send_error}")

    async def connect(self):
        """
        Подключение к WebSocket.

        Проверяет:
        1. Аутентификация пользователя
        2. Доступ к чату (can_access_chat) - cached via _access_checked flag to avoid
           re-verification during disconnect/reconnect scenarios

        Connection order (critical for race condition prevention):
        1. accept() - confirm connection first
        2. group_add() - add to group after confirmation
        3. group_send() - broadcast after settled connection
        """
        self.room_id = self.scope["url_route"]["kwargs"]["room_id"]
        self.room_group_name = f"chat_{self.room_id}"
        self.user = self.scope.get("user")

        user_id = self._get_user_id()
        logger.info(f"User {user_id} attempting to connect to chat {self.room_id}")

        if not self.user or not self.user.is_authenticated:
            logger.warning(f"Unauthenticated connection attempt to chat {self.room_id}")
            await self.close()
            return

        has_access = await self._check_access()
        if not has_access:
            user_id = self._get_user_id()
            logger.warning(f"User {user_id} denied access to chat {self.room_id}")
            await self.close()
            return

        self._access_checked = True
        await self.accept()

        register_consumer(self)

        await self.channel_layer.group_add(self.room_group_name, self.channel_name)

        self._heartbeat_task = asyncio.create_task(self._send_heartbeat())

        user_id = self._get_user_id()
        logger.info(f"User {user_id} connected to chat {self.room_id}")

        try:
            await self.channel_layer.group_send(
                self.room_group_name,
                {
                    "type": "user_joined",
                    "user_id": self.user.id,
                    "username": self.user.get_full_name() or self.user.username,
                },
            )
        except Exception as e:
            user_id = self._get_user_id()
            await self._broadcast_error_handler(
                e,
                "user_joined",
                {
                    "room_id": self.room_id,
                    "user_id": user_id,
                },
            )

    async def disconnect(self, close_code):
        """Отключение от WebSocket"""
        if self._disconnected:
            return
        self._disconnected = True

        if self._heartbeat_task and not self._heartbeat_task.done():
            self._heartbeat_task.cancel()
            try:
                await self._heartbeat_task
            except asyncio.CancelledError:
                pass
            except Exception as e:
                logger.warning(f"Error cancelling heartbeat task: {e}")

        unregister_consumer(self)

        try:
            if hasattr(self, "room_group_name"):
                try:
                    if hasattr(self, "user") and self.user:
                        user_id = self._get_user_id()
                        await self.channel_layer.group_send(
                            self.room_group_name,
                            {
                                "type": "user_left",
                                "user_id": user_id,
                            },
                        )
                except Exception as e:
                    user_id = self._get_user_id()
                    await self._broadcast_error_handler(
                        e,
                        "user_left",
                        {
                            "room_id": self.room_id,
                            "user_id": user_id,
                        },
                    )
                finally:
                    await self.channel_layer.group_discard(self.room_group_name, self.channel_name)
        except Exception as e:
            logger.error(f"Unexpected error in disconnect: {e}")

        if hasattr(self, "user") and hasattr(self, "room_id"):
            user_id = self._get_user_id()
            logger.info(f"User {user_id} disconnected from chat {self.room_id}")
        elif hasattr(self, "room_id"):
            logger.info(f"Unauthenticated connection disconnected from chat {self.room_id}")
        else:
            logger.info("Connection disconnected before room_id was set")

    async def receive(self, text_data):
        """
        Получить сообщение от фронтенда.

        Формат: JSON
        {
            "type": "message_send" | "message_delete" | "message_edit" | "typing" | "read",
            "data": {...}
        }
        """
        user_id = self._get_user_id()
        try:
            data = json.loads(text_data)
        except json.JSONDecodeError:
            logger.error(f"Invalid JSON from user {user_id}: {text_data}")
            await self.send_error("Invalid JSON format")
            return

        if not isinstance(data, dict):
            logger.warning(f"Invalid message format from user {user_id}: not a dict")
            await self.send_error("Message must be a JSON object")
            return

        if "type" not in data:
            logger.warning(f"Missing 'type' field in message from user {user_id}")
            await self.send_error("Message must contain 'type' field")
            return

        event_type = data.get("type")
        valid_types = [
            "message_send",
            "message_delete",
            "message_edit",
            "typing",
            "read",
        ]

        if event_type not in valid_types:
            logger.warning(
                f"Invalid event type '{event_type}' from user {user_id}. "
                f"Valid types: {valid_types}"
            )
            await self.send_error(f"Invalid event type. Valid types are: {', '.join(valid_types)}")
            return

        if event_type == "message_send":
            await self._handle_message_send(data.get("data", {}))
        elif event_type == "message_delete":
            await self._handle_message_delete(data.get("data", {}))
        elif event_type == "message_edit":
            await self._handle_message_edit(data.get("data", {}))
        elif event_type == "typing":
            await self._handle_typing(data.get("data", {}))
        elif event_type == "read":
            await self._handle_read()

    async def _handle_message_send(self, data):
        """Обработка отправки сообщения"""
        content = data.get("content", "").strip()

        if not content:
            await self.send_error("Message content cannot be empty")
            return

        if len(content) > MESSAGE_MAX_LENGTH:
            await self.send_error(f"Message is too long (max {MESSAGE_MAX_LENGTH} chars)")
            return

        message = await self._create_message(content)

        if not message:
            await self.send_error("Failed to create message")
            return

        try:
            await self.channel_layer.group_send(
                self.room_group_name,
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
        except Exception as e:
            user_id = self._get_user_id()
            await self._broadcast_error_handler(
                e,
                "chat_message",
                {
                    "room_id": self.room_id,
                    "user_id": user_id,
                    "message_id": message["id"],
                },
            )

        await self.send(
            text_data=json.dumps(
                {
                    "type": "message_delivered",
                    "message_id": message["id"],
                    "delivered_at": message["created_at"],
                }
            )
        )

    async def _handle_message_delete(self, data):
        """Обработка удаления сообщения (soft delete)"""
        message_id = data.get("message_id")

        if not message_id:
            await self.send_error("message_id is required")
            return

        success = await self._delete_message(message_id)

        if not success:
            await self.send_error("Failed to delete message or access denied")
            return

        try:
            await self.channel_layer.group_send(
                self.room_group_name,
                {
                    "type": "message_deleted",
                    "message_id": message_id,
                },
            )
        except Exception as e:
            user_id = self._get_user_id()
            await self._broadcast_error_handler(
                e,
                "message_deleted",
                {
                    "room_id": self.room_id,
                    "user_id": user_id,
                    "message_id": message_id,
                },
            )

    async def _handle_message_edit(self, data):
        """Обработка редактирования сообщения"""
        message_id = data.get("message_id")
        content = data.get("content", "").strip()

        if not message_id:
            await self.send_error("message_id is required")
            return

        if not content:
            await self.send_error("New content cannot be empty")
            return

        if len(content) > MESSAGE_MAX_LENGTH:
            await self.send_error(f"Message is too long (max {MESSAGE_MAX_LENGTH} chars)")
            return

        message = await self._update_message(message_id, content)

        if not message:
            await self.send_error("Failed to edit message or access denied")
            return

        try:
            await self.channel_layer.group_send(
                self.room_group_name,
                {
                    "type": "message_edited",
                    "message_id": message_id,
                    "content": content,
                    "edited_at": message.get("updated_at"),
                },
            )
        except Exception as e:
            user_id = self._get_user_id()
            await self._broadcast_error_handler(
                e,
                "message_edited",
                {
                    "room_id": self.room_id,
                    "user_id": user_id,
                    "message_id": message_id,
                    "content_length": len(content),
                },
            )

    async def _handle_typing(self, data):
        """Обработка индикатора печати"""
        is_typing = data.get("is_typing", False)
        user_id = self._get_user_id()

        try:
            await self.channel_layer.group_send(
                self.room_group_name,
                {
                    "type": "user_typing",
                    "user_id": user_id,
                    "username": self.user.get_full_name() or self.user.username
                    if hasattr(self, "user") and self.user
                    else "unknown",
                    "is_typing": is_typing,
                },
            )
        except Exception as e:
            await self._broadcast_error_handler(
                e,
                "user_typing",
                {
                    "room_id": self.room_id,
                    "user_id": user_id,
                    "is_typing": is_typing,
                },
            )

    async def _handle_read(self):
        """Обработка отметить как прочитанное"""
        await self._mark_as_read()

        user_id = self._get_user_id()
        try:
            await self.channel_layer.group_send(
                self.room_group_name,
                {
                    "type": "messages_read",
                    "user_id": user_id,
                },
            )
        except Exception as e:
            await self._broadcast_error_handler(
                e,
                "messages_read",
                {
                    "room_id": self.room_id,
                    "user_id": user_id,
                },
            )

    async def chat_message(self, event):
        """Broadcast нового сообщения"""
        await self.send(
            text_data=json.dumps(
                {
                    "type": "message_new",
                    "data": {
                        "message_id": event["message_id"],
                        "sender_id": event["sender_id"],
                        "sender_name": event["sender_name"],
                        "content": event["content"],
                        "created_at": event["created_at"],
                        "is_edited": event["is_edited"],
                    },
                }
            )
        )

    async def message_deleted(self, event):
        """Broadcast удаления сообщения"""
        await self.send(
            text_data=json.dumps(
                {"type": "message_deleted", "data": {"message_id": event["message_id"]}}
            )
        )

    async def message_edited(self, event):
        """Broadcast редактирования сообщения"""
        await self.send(
            text_data=json.dumps(
                {
                    "type": "message_edited",
                    "data": {
                        "message_id": event["message_id"],
                        "content": event["content"],
                    },
                }
            )
        )

    async def user_typing(self, event):
        """Broadcast typing индикатора"""
        await self.send(
            text_data=json.dumps(
                {
                    "type": "user_typing",
                    "data": {
                        "user_id": event["user_id"],
                        "username": event["username"],
                        "is_typing": event["is_typing"],
                    },
                }
            )
        )

    async def user_joined(self, event):
        """Broadcast присоединения пользователя"""
        await self.send(
            text_data=json.dumps(
                {
                    "type": "user_joined",
                    "data": {
                        "user_id": event["user_id"],
                        "username": event["username"],
                    },
                }
            )
        )

    async def user_left(self, event):
        """Broadcast отключения пользователя"""
        await self.send(
            text_data=json.dumps({"type": "user_left", "data": {"user_id": event["user_id"]}})
        )

    async def messages_read(self, event):
        """Broadcast прочитанных сообщений"""
        await self.send(
            text_data=json.dumps({"type": "messages_read", "data": {"user_id": event["user_id"]}})
        )

    @database_sync_to_async
    def _check_access(self):
        """Проверить доступ к чату"""
        try:
            chat = ChatRoom.objects.get(id=self.room_id, is_active=True)
            return ChatService.can_access_chat(self.user, chat)
        except ChatRoom.DoesNotExist:
            return False

    @database_sync_to_async
    def _create_message(self, content):
        """Создать сообщение в БД"""
        try:
            chat = ChatRoom.objects.get(id=self.room_id, is_active=True)
            message = ChatService.create_message(self.user, chat, content, message_type="text")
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

    @database_sync_to_async
    def _delete_message(self, message_id):
        """Удалить сообщение (soft delete)"""
        try:
            message = Message.objects.get(id=message_id, room_id=self.room_id)
            if message.sender_id != self.user.id and not self.user.is_staff:
                return False
            ChatService.delete_message(self.user, message)
            return True
        except Message.DoesNotExist:
            return False
        except Exception as e:
            logger.error(f"Failed to delete message: {e}")
            return False

    @database_sync_to_async
    def _update_message(self, message_id, content):
        """Обновить сообщение"""
        try:
            message = Message.objects.get(id=message_id, room_id=self.room_id)
            if message.sender_id != self.user.id:
                return None
            message.content = content
            message = ChatService.update_message(self.user, message)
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

    @database_sync_to_async
    def _mark_as_read(self):
        """Отметить сообщения как прочитанные"""
        try:
            chat = ChatRoom.objects.get(id=self.room_id, is_active=True)
            ChatService.mark_messages_as_read(self.user, chat)
            return True
        except Exception as e:
            logger.error(f"Failed to mark as read: {e}")
            return False

    async def send_error(self, error_message):
        """Отправить error сообщение фронтенду"""
        await self.send(text_data=json.dumps({"type": "error", "data": {"message": error_message}}))

    async def graceful_shutdown(self):
        """Graceful shutdown - close WebSocket connection cleanly"""
        if not self._disconnected:
            try:
                await self.close()
            except Exception as e:
                logger.warning(f"Error during graceful shutdown: {e}")
