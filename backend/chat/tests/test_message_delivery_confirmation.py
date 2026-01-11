import asyncio
import json
from unittest.mock import patch

from channels.testing import WebsocketCommunicator
from chat.consumers import ChatConsumer
from chat.models import ChatParticipant, ChatRoom
from django.contrib.auth import get_user_model
from django.test import TestCase

User = get_user_model()


class MessageDeliveryConfirmationTestCase(TestCase):
    """Тесты для message delivery confirmation в WebSocket"""

    def setUp(self):
        """Создать тестовые данные"""
        self.user1 = User.objects.create_user(
            username="user1", password="pass", role="student", is_active=True
        )
        self.user2 = User.objects.create_user(
            username="user2", password="pass", role="student", is_active=True
        )
        self.chat = ChatRoom.objects.create(
            name="Test Chat",
            created_by=self.user1,
            type="direct",
        )
        ChatParticipant.objects.create(user=self.user1, room=self.chat)
        ChatParticipant.objects.create(user=self.user2, room=self.chat)

    @patch("chat.consumers.register_consumer")
    @patch("chat.consumers.unregister_consumer")
    async def test_message_delivered_event_sent_to_sender(
        self, mock_unregister, mock_register
    ):
        """
        После успешного создания сообщения, отправитель должен получить
        message_delivered event с message_id и delivered_at
        """
        communicator = WebsocketCommunicator(
            ChatConsumer.as_asgi(), f"ws://testserver/ws/chat/{self.chat.id}/"
        )
        communicator.scope["user"] = self.user1
        communicator.scope["url_route"] = {"kwargs": {"room_id": str(self.chat.id)}}

        connected, subprotocol = await communicator.connect()
        self.assertTrue(connected)

        await communicator.send_json_to(
            {
                "type": "message_send",
                "data": {"content": "Test message for delivery confirmation"},
            }
        )

        response = None
        for _ in range(5):
            response = await asyncio.wait_for(
                communicator.receive_json_from(), timeout=5.0
            )
            if response.get("type") == "message_delivered":
                break

        self.assertIsNotNone(response)
        self.assertEqual(response["type"], "message_delivered")
        self.assertIn("message_id", response)
        self.assertIn("delivered_at", response)
        self.assertIsNotNone(response["message_id"])
        self.assertIsNotNone(response["delivered_at"])

        await communicator.disconnect()
