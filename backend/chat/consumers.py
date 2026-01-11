import asyncio
import json
import logging

from channels.generic.websocket import AsyncWebsocketConsumer
from chat.broadcast import EventBroadcaster
from chat.errors import ErrorHandler
from chat.handlers.message_handlers import MessageHandler
from chat.heartbeat import HeartbeatManager
from chat.operations import ChatOperations
from chat.signals import register_consumer, unregister_consumer
from chat.state import ConnectionState
from django.contrib.auth import get_user_model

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
        self._state = ConnectionState.CONNECTING
        self._access_checked = False
        self.heartbeat_manager = None
        self._lifecycle_lock = asyncio.Lock()

    def _get_user_id(self):
        """Safe user_id extraction for logging"""
        return self.user.id if hasattr(self, "user") and self.user else "unknown"

    async def connect(self):
        """
        Подключение к WebSocket.

        Проверяет:
        1. Аутентификация пользователя
        2. Доступ к чату (can_access_chat) - cached via _access_checked flag

        Connection order (critical for race condition prevention):
        1. accept() - confirm connection first
        2. group_add() - add to group after confirmation
        3. group_send() - broadcast after settled connection
        4. heartbeat_manager.start() - start heartbeat LAST with state check

        State transitions: CONNECTING → CONNECTED (or DISCONNECTED on error)
        """
        self.room_id = self.scope["url_route"]["kwargs"]["room_id"]
        self.room_group_name = f"chat_{self.room_id}"
        self.user = self.scope.get("user")

        user_id = self._get_user_id()
        logger.info(f"User {user_id} attempting to connect to chat {self.room_id}")

        if self._state != ConnectionState.CONNECTING:
            logger.warning(f"Connection attempt in state {self._state}, aborting")
            await self.close()
            return

        if not self.user or not self.user.is_authenticated:
            logger.warning(f"Unauthenticated connection attempt to chat {self.room_id}")
            await self.close()
            self._state = ConnectionState.DISCONNECTED
            return

        has_access = await ChatOperations.check_access(self.user, self.room_id)
        if not has_access:
            user_id = self._get_user_id()
            logger.warning(f"User {user_id} denied access to chat {self.room_id}")
            await self.close()
            self._state = ConnectionState.DISCONNECTED
            return

        self._access_checked = True

        if self._state != ConnectionState.CONNECTING:
            logger.debug(
                f"Connection cancelled for user {user_id}: disconnect called during auth"
            )
            await self.close()
            self._state = ConnectionState.DISCONNECTED
            return

        async with self._lifecycle_lock:
            logger.debug(f"User {user_id}: acquired lifecycle lock for accept()")

            if self._state != ConnectionState.CONNECTING:
                logger.debug(
                    f"Connection cancelled for user {user_id}: state is {self._state}, not CONNECTING"
                )
                await self.close()
                return

            await self.accept()
            logger.debug(f"User {user_id}: accepted WebSocket connection")

            if self._state != ConnectionState.CONNECTING:
                logger.debug(
                    f"Connection cancelled for user {user_id}: disconnect called after accept()"
                )
                return

            register_consumer(self)
            logger.debug(f"User {user_id}: registered consumer")

            await self.channel_layer.group_add(self.room_group_name, self.channel_name)
            logger.debug(f"User {user_id}: added to group {self.room_group_name}")

            if self._state == ConnectionState.CONNECTING:
                self.heartbeat_manager = HeartbeatManager(self)
                try:
                    await self.heartbeat_manager.start()
                    logger.debug(f"User {user_id}: started heartbeat manager")

                    self._state = ConnectionState.CONNECTED
                    logger.debug(
                        f"User {user_id}: state transition CONNECTING → CONNECTED"
                    )
                except (ValueError, RuntimeError) as e:
                    logger.error(f"Failed to start heartbeat for user {user_id}: {e}")
                    self.heartbeat_manager = None
                    self._state = ConnectionState.DISCONNECTED
                    await self.close()
                    return
            else:
                logger.debug(
                    f"Connection cancelled for user {user_id}: disconnect called before state transition"
                )

        if self._state == ConnectionState.CONNECTED:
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
                await ErrorHandler.broadcast_error(
                    self,
                    e,
                    "user_joined",
                    {
                        "room_id": self.room_id,
                        "user_id": user_id,
                    },
                )

            user_id = self._get_user_id()
            logger.info(f"User {user_id} connected to chat {self.room_id}")

    async def disconnect(self, close_code):
        """
        Отключение от WebSocket.

        State transitions: CONNECTING/CONNECTED → DISCONNECTED
        Guard checks ensure idempotency and proper cleanup.
        """
        if self._state == ConnectionState.DISCONNECTED:
            logger.debug(f"User {self._get_user_id()}: already disconnected, skipping")
            return

        async with self._lifecycle_lock:
            logger.debug(
                f"User {self._get_user_id()}: acquired lifecycle lock for disconnect()"
            )

            if self._state == ConnectionState.DISCONNECTED:
                logger.debug(
                    f"User {self._get_user_id()}: already disconnected in locked section, skipping"
                )
                return

            old_state = self._state
            self._state = ConnectionState.DISCONNECTED
            logger.debug(
                f"User {self._get_user_id()}: state transition {old_state} → DISCONNECTED"
            )

            if self.heartbeat_manager:
                logger.debug(f"User {self._get_user_id()}: stopping heartbeat manager")
                await self.heartbeat_manager.stop()
                self.heartbeat_manager = None

            unregister_consumer(self)
            logger.debug(f"User {self._get_user_id()}: unregistered consumer")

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
                        await ErrorHandler.broadcast_error(
                            self,
                            e,
                            "user_left",
                            {
                                "room_id": self.room_id,
                                "user_id": user_id,
                            },
                        )
                    finally:
                        await self.channel_layer.group_discard(
                            self.room_group_name, self.channel_name
                        )
                        logger.debug(
                            f"User {self._get_user_id()}: discarded from group {self.room_group_name}"
                        )
            except Exception as e:
                logger.error(f"Unexpected error in disconnect: {e}")

        if hasattr(self, "user") and hasattr(self, "room_id"):
            user_id = self._get_user_id()
            logger.info(f"User {user_id} disconnected from chat {self.room_id}")
        elif hasattr(self, "room_id"):
            logger.info(
                f"Unauthenticated connection disconnected from chat {self.room_id}"
            )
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
            await ErrorHandler.send_to_client(self, "Invalid JSON format")
            return

        if not isinstance(data, dict):
            logger.warning(f"Invalid message format from user {user_id}: not a dict")
            await ErrorHandler.send_to_client(self, "Message must be a JSON object")
            return

        if "type" not in data:
            logger.warning(f"Missing 'type' field in message from user {user_id}")
            await ErrorHandler.send_to_client(self, "Message must contain 'type' field")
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
            await ErrorHandler.send_to_client(
                self, f"Invalid event type. Valid types are: {', '.join(valid_types)}"
            )
            return

        if event_type == "message_send":
            await MessageHandler.handle_send(self, data.get("data", {}))
        elif event_type == "message_delete":
            await MessageHandler.handle_delete(self, data.get("data", {}))
        elif event_type == "message_edit":
            await MessageHandler.handle_edit(self, data.get("data", {}))
        elif event_type == "typing":
            await MessageHandler.handle_typing(self, data.get("data", {}))
        elif event_type == "read":
            await MessageHandler.handle_read(self)

    async def chat_message(self, event):
        """Broadcast нового сообщения"""
        await EventBroadcaster.message(self, event)

    async def message_deleted(self, event):
        """Broadcast удаления сообщения"""
        await EventBroadcaster.message_deleted(self, event)

    async def message_edited(self, event):
        """Broadcast редактирования сообщения"""
        await EventBroadcaster.message_edited(self, event)

    async def user_typing(self, event):
        """Broadcast typing индикатора"""
        await EventBroadcaster.user_typing(self, event)

    async def user_joined(self, event):
        """Broadcast присоединения пользователя"""
        await EventBroadcaster.user_joined(self, event)

    async def user_left(self, event):
        """Broadcast отключения пользователя"""
        await EventBroadcaster.user_left(self, event)

    async def messages_read(self, event):
        """Broadcast прочитанных сообщений"""
        await EventBroadcaster.messages_read(self, event)

    async def graceful_shutdown(self):
        """Graceful shutdown - close WebSocket connection cleanly"""
        if self._state != ConnectionState.DISCONNECTED:
            try:
                await self.close()
            except Exception as e:
                logger.warning(f"Error during graceful shutdown: {e}")
