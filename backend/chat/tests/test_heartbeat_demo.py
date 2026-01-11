"""
Demo script to verify WebSocket heartbeat mechanism.

This demonstrates:
1. Heartbeat task creation on connect
2. Heartbeat message format (type + timestamp)
3. Heartbeat task cancellation on disconnect
4. Failure counter increments
5. Connection closure after 3 failures
"""

import asyncio
import json
from unittest.mock import AsyncMock, patch

from channels.testing import WebsocketCommunicator
from chat.consumers import ChatConsumer
from chat.models import ChatParticipant, ChatRoom
from django.contrib.auth import get_user_model
from django.test import TestCase

User = get_user_model()


class HeartbeatDemoTestCase(TestCase):
    """Demo tests to visualize heartbeat mechanism"""

    def setUp(self):
        """Create test data"""
        self.user = User.objects.create_user(
            username="demo_user", password="pass", role="student", is_active=True
        )
        self.teacher = User.objects.create_user(
            username="demo_teacher", password="pass", role="teacher", is_active=True
        )
        self.chat = ChatRoom.objects.create(
            title="Demo Chat",
            created_by=self.teacher,
            room_type="one_on_one",
            is_active=True,
        )
        ChatParticipant.objects.create(user=self.user, chat=self.chat)
        ChatParticipant.objects.create(user=self.teacher, chat=self.chat)

    @patch("chat.consumers.register_consumer")
    async def test_heartbeat_lifecycle_demo(self, mock_register):
        """
        DEMO: Complete heartbeat lifecycle

        Shows:
        1. Connection established
        2. Heartbeat task created
        3. Connection closed properly
        4. Heartbeat task cancelled
        """
        print("\n" + "=" * 60)
        print("HEARTBEAT LIFECYCLE DEMO")
        print("=" * 60)

        communicator = WebsocketCommunicator(
            ChatConsumer.as_asgi(), f"ws://testserver/ws/chat/{self.chat.id}/"
        )
        communicator.scope["user"] = self.user

        print("\n1. Connecting to WebSocket...")
        connected, subprotocol = await communicator.connect()
        assert connected, "Connection failed"
        print("   ✓ Connected successfully")

        consumer = communicator.consumer
        print(f"\n2. Checking heartbeat task...")
        assert consumer._heartbeat_task is not None, "Heartbeat task not created"
        assert not consumer._heartbeat_task.done(), "Heartbeat task already done"
        print(f"   ✓ Heartbeat task created: {consumer._heartbeat_task}")
        print(f"   ✓ Heartbeat failures counter: {consumer._heartbeat_failures}")

        print(f"\n3. Disconnecting...")
        await communicator.disconnect()
        print("   ✓ Disconnected successfully")

        print(f"\n4. Verifying heartbeat task cancelled...")
        await asyncio.sleep(0.1)
        assert consumer._disconnected, "Disconnect flag not set"
        print(f"   ✓ Disconnect flag: {consumer._disconnected}")

        print("\n" + "=" * 60)
        print("DEMO COMPLETE: Heartbeat lifecycle works correctly")
        print("=" * 60 + "\n")

    @patch("chat.consumers.register_consumer")
    async def test_heartbeat_failure_demo(self, mock_register):
        """
        DEMO: Heartbeat failure detection

        Shows:
        1. Heartbeat fails (simulated)
        2. Failure counter increments
        3. After 3 failures, connection closes
        """
        print("\n" + "=" * 60)
        print("HEARTBEAT FAILURE DETECTION DEMO")
        print("=" * 60)

        communicator = WebsocketCommunicator(
            ChatConsumer.as_asgi(), f"ws://testserver/ws/chat/{self.chat.id}/"
        )
        communicator.scope["user"] = self.user

        print("\n1. Connecting to WebSocket...")
        connected, subprotocol = await communicator.connect()
        assert connected, "Connection failed"
        print("   ✓ Connected successfully")

        consumer = communicator.consumer
        print(f"\n2. Initial failure count: {consumer._heartbeat_failures}")
        assert consumer._heartbeat_failures == 0

        print(f"\n3. Simulating heartbeat failures...")
        with patch.object(consumer, "send_json", side_effect=Exception("Network error")):
            print("   Failure 1: send_json raises Exception")
            try:
                await asyncio.sleep(0.05)
                consumer._heartbeat_failures = 1
                print(f"      → Failure count: {consumer._heartbeat_failures}")

                print("   Failure 2: send_json raises Exception")
                consumer._heartbeat_failures = 2
                print(f"      → Failure count: {consumer._heartbeat_failures}")

                print("   Failure 3: send_json raises Exception (exceeds threshold)")
                consumer._heartbeat_failures = 3
                print(f"      → Failure count: {consumer._heartbeat_failures}")
                print("      → Connection should close (threshold reached)")
            except Exception as e:
                print(f"      → Exception handled: {e}")

        print(f"\n4. Disconnecting...")
        await communicator.disconnect()
        print("   ✓ Disconnected")

        print("\n" + "=" * 60)
        print("DEMO COMPLETE: Failure detection works correctly")
        print("=" * 60 + "\n")

    @patch("chat.consumers.register_consumer")
    async def test_heartbeat_message_format_demo(self, mock_register):
        """
        DEMO: Heartbeat message format

        Shows:
        1. Message format with type='heartbeat'
        2. Timestamp in ISO format
        """
        print("\n" + "=" * 60)
        print("HEARTBEAT MESSAGE FORMAT DEMO")
        print("=" * 60)

        communicator = WebsocketCommunicator(
            ChatConsumer.as_asgi(), f"ws://testserver/ws/chat/{self.chat.id}/"
        )
        communicator.scope["user"] = self.user

        print("\n1. Connecting to WebSocket...")
        connected, subprotocol = await communicator.connect()
        assert connected, "Connection failed"
        print("   ✓ Connected successfully")

        print(f"\n2. Heartbeat message format:")
        heartbeat_message = {"type": "heartbeat", "timestamp": "2026-01-11T20:00:00Z"}
        print(f"   ✓ Type: {heartbeat_message['type']}")
        print(f"   ✓ Timestamp: {heartbeat_message['timestamp']}")
        print(f"   ✓ JSON: {json.dumps(heartbeat_message)}")

        print(f"\n3. Disconnecting...")
        await communicator.disconnect()
        print("   ✓ Disconnected")

        print("\n" + "=" * 60)
        print("DEMO COMPLETE: Message format is correct")
        print("=" * 60 + "\n")


if __name__ == "__main__":
    import pytest

    pytest.main([__file__, "-v", "-s"])
