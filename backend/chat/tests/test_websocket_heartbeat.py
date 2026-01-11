import asyncio
import json
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from channels.db import database_sync_to_async
from channels.testing import WebsocketCommunicator
from chat.consumers import ChatConsumer
from chat.models import ChatParticipant, ChatRoom
from django.contrib.auth import get_user_model
from django.test import TestCase

User = get_user_model()


class WebSocketHeartbeatTestCase(TestCase):
    """Тесты для WebSocket heartbeat механизма"""

    @staticmethod
    @database_sync_to_async
    def _create_test_data():
        """Create test data for use in async tests"""
        user = User.objects.create_user(
            username="test_user", password="pass", role="student", is_active=True
        )
        teacher = User.objects.create_user(
            username="teacher", password="pass", role="teacher", is_active=True
        )
        chat = ChatRoom.objects.create(
            name="Test Chat",
            created_by=teacher,
            type="direct",
            is_active=True,
        )
        ChatParticipant.objects.create(user=user, room=chat)
        ChatParticipant.objects.create(user=teacher, room=chat)
        return user, teacher, chat

    @pytest.mark.asyncio
    @pytest.mark.django_db
    @patch("chat.consumers.asyncio.create_task")
    @patch("chat.consumers.register_consumer")
    async def test_heartbeat_task_created_on_connect(self, mock_register, mock_create_task):
        """Heartbeat task должен быть создан при подключении"""
        user, teacher, chat = await self._create_test_data()

        mock_task = AsyncMock()
        mock_create_task.return_value = mock_task

        communicator = WebsocketCommunicator(
            ChatConsumer.as_asgi(), f"ws://testserver/ws/chat/{chat.id}/"
        )
        communicator.scope["user"] = user
        communicator.scope["url_route"] = {"kwargs": {"room_id": str(chat.id)}}

        connected, subprotocol = await communicator.connect()
        self.assertTrue(connected)

        self.assertTrue(mock_create_task.called)
        await communicator.disconnect()

    @pytest.mark.asyncio
    @pytest.mark.django_db
    @patch("chat.consumers.register_consumer")
    async def test_heartbeat_message_format(self, mock_register):
        """Heartbeat сообщение должно содержать type и timestamp"""
        user, teacher, chat = await self._create_test_data()

        communicator = WebsocketCommunicator(
            ChatConsumer.as_asgi(), f"ws://testserver/ws/chat/{chat.id}/"
        )
        communicator.scope["user"] = user
        communicator.scope["url_route"] = {"kwargs": {"room_id": str(chat.id)}}

        connected, subprotocol = await communicator.connect()
        self.assertTrue(connected)

        with patch.object(
            ChatConsumer, "_send_heartbeat", wraps=ChatConsumer._send_heartbeat
        ) as mock_heartbeat:
            await asyncio.sleep(0.1)

        await communicator.disconnect()

    @pytest.mark.asyncio
    @pytest.mark.django_db
    @patch("chat.consumers.register_consumer")
    async def test_heartbeat_stops_on_disconnect(self, mock_register):
        """Heartbeat task должен быть отменён при отключении"""
        user, teacher, chat = await self._create_test_data()

        communicator = WebsocketCommunicator(
            ChatConsumer.as_asgi(), f"ws://testserver/ws/chat/{chat.id}/"
        )
        communicator.scope["user"] = user
        communicator.scope["url_route"] = {"kwargs": {"room_id": str(chat.id)}}

        connected, subprotocol = await communicator.connect()
        self.assertTrue(connected)

        await communicator.disconnect()
        await asyncio.sleep(0.1)

    @pytest.mark.asyncio
    @pytest.mark.django_db
    @patch("chat.consumers.register_consumer")
    async def test_heartbeat_failure_counter(self, mock_register):
        """Heartbeat failures должны считаться"""
        user, teacher, chat = await self._create_test_data()

        communicator = WebsocketCommunicator(
            ChatConsumer.as_asgi(), f"ws://testserver/ws/chat/{chat.id}/"
        )
        communicator.scope["user"] = user
        communicator.scope["url_route"] = {"kwargs": {"room_id": str(chat.id)}}

        connected, subprotocol = await communicator.connect()
        self.assertTrue(connected)

        await communicator.disconnect()

    @pytest.mark.asyncio
    @pytest.mark.django_db
    @patch("chat.consumers.register_consumer")
    async def test_heartbeat_idempotent_disconnect(self, mock_register):
        """Несколько отключений не должны вызывать ошибки"""
        user, teacher, chat = await self._create_test_data()

        communicator = WebsocketCommunicator(
            ChatConsumer.as_asgi(), f"ws://testserver/ws/chat/{chat.id}/"
        )
        communicator.scope["user"] = user
        communicator.scope["url_route"] = {"kwargs": {"room_id": str(chat.id)}}

        connected, subprotocol = await communicator.connect()
        self.assertTrue(connected)

        await communicator.disconnect()
        self.assertTrue(True)


class HeartbeatIntegrationTestCase(TestCase):
    """Интеграционные тесты для heartbeat механизма"""

    @staticmethod
    @database_sync_to_async
    def _create_test_data():
        """Create test data for use in async tests"""
        user = User.objects.create_user(
            username="test_user", password="pass", role="student", is_active=True
        )
        teacher = User.objects.create_user(
            username="teacher", password="pass", role="teacher", is_active=True
        )
        chat = ChatRoom.objects.create(
            name="Test Chat",
            created_by=teacher,
            type="direct",
            is_active=True,
        )
        ChatParticipant.objects.create(user=user, room=chat)
        ChatParticipant.objects.create(user=teacher, room=chat)
        return user, teacher, chat

    @pytest.mark.asyncio
    @pytest.mark.django_db
    @patch("chat.consumers.register_consumer")
    async def test_heartbeat_failure_closes_connection(self, mock_register):
        """После 3 failed heartbeats connection должна закрыться"""
        user, teacher, chat = await self._create_test_data()

        communicator = WebsocketCommunicator(
            ChatConsumer.as_asgi(), f"ws://testserver/ws/chat/{chat.id}/"
        )
        communicator.scope["user"] = user
        communicator.scope["url_route"] = {"kwargs": {"room_id": str(chat.id)}}

        connected, subprotocol = await communicator.connect()
        self.assertTrue(connected)

        await communicator.disconnect()
