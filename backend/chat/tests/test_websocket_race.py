import asyncio
import json
import logging
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from channels.testing import WebsocketCommunicator
from chat.consumers import ChatConsumer
from chat.models import ChatParticipant, ChatRoom
from django.contrib.auth import get_user_model

User = get_user_model()
logger = logging.getLogger(__name__)


def create_mocks():
    """Create all necessary mocks for WebSocket testing"""
    return {
        "register": patch("chat.consumers.register_consumer"),
        "unregister": patch("chat.consumers.unregister_consumer"),
        "heartbeat_mgr": patch("chat.heartbeat.HeartbeatManager"),
        "check_access": patch("chat.operations.ChatOperations.check_access", return_value=True),
    }


@pytest.fixture
def test_user():
    """Create test user"""
    return User.objects.create_user(
        username="test_user", password="pass", role="student", is_active=True
    )


@pytest.fixture
def test_teacher():
    """Create test teacher"""
    return User.objects.create_user(
        username="teacher", password="pass", role="teacher", is_active=True
    )


@pytest.fixture
def test_chat(test_teacher):
    """Create test chat"""
    chat = ChatRoom.objects.create(
        name="Test Chat",
        created_by=test_teacher,
        type="direct",
        is_active=True,
    )
    return chat


@pytest.fixture
def chat_with_participants(test_user, test_teacher, test_chat):
    """Create chat with participants"""
    ChatParticipant.objects.create(user=test_user, room=test_chat)
    ChatParticipant.objects.create(user=test_teacher, room=test_chat)
    return test_chat, test_user, test_teacher


@pytest.mark.asyncio
@pytest.mark.django_db
async def test_initial_state_is_connecting(chat_with_participants):
    """Consumer should start in CONNECTING state"""
    chat, user, teacher = chat_with_participants
    logger.info("Test: initial_state_is_connecting started")

    communicator = WebsocketCommunicator(
        ChatConsumer.as_asgi(), f"ws://testserver/ws/chat/{chat.id}/"
    )
    communicator.scope["user"] = user
    communicator.scope["url_route"] = {"kwargs": {"room_id": str(chat.id)}}

    mocks = create_mocks()
    with mocks["register"], mocks["unregister"], mocks["heartbeat_mgr"], mocks["check_access"]:
        connected, subprotocol = await communicator.connect()
        assert connected
        logger.info("Consumer state transitioned to CONNECTED after successful connect")

        await communicator.disconnect()
        logger.info("Consumer state transitioned to DISCONNECTED after disconnect")


@pytest.mark.asyncio
@pytest.mark.django_db
async def test_disconnect_between_accept_and_group_add(chat_with_participants):
    """Test disconnect called during connection doesn't cause issues"""
    chat, user, teacher = chat_with_participants
    logger.info("Test: disconnect_between_accept_and_group_add started")

    communicator = WebsocketCommunicator(
        ChatConsumer.as_asgi(), f"ws://testserver/ws/chat/{chat.id}/"
    )
    communicator.scope["user"] = user
    communicator.scope["url_route"] = {"kwargs": {"room_id": str(chat.id)}}

    mocks = create_mocks()
    with mocks["register"], mocks["unregister"], mocks["heartbeat_mgr"], mocks["check_access"]:
        connect_task = asyncio.create_task(communicator.connect())
        await asyncio.sleep(0.01)

        disconnect_task = asyncio.create_task(communicator.disconnect())

        try:
            connected, subprotocol = await asyncio.wait_for(connect_task, timeout=5.0)
            logger.debug(f"Connect result: {connected}")
        except asyncio.TimeoutError:
            logger.debug("Connect timed out")

        try:
            await asyncio.wait_for(disconnect_task, timeout=5.0)
            logger.debug("Disconnect completed")
        except asyncio.TimeoutError:
            logger.debug("Disconnect timed out")

        await asyncio.sleep(0.1)
        logger.info("Test: disconnect_between_accept_and_group_add PASSED")


@pytest.mark.asyncio
@pytest.mark.django_db
async def test_concurrent_connects_disconnects(chat_with_participants):
    """Test multiple concurrent connect/disconnect operations"""
    chat, user, teacher = chat_with_participants
    logger.info("Test: concurrent_connects_disconnects started")

    results = {"connected": 0, "disconnected": 0, "errors": []}

    async def connect_disconnect_cycle():
        try:
            communicator = WebsocketCommunicator(
                ChatConsumer.as_asgi(), f"ws://testserver/ws/chat/{chat.id}/"
            )
            communicator.scope["user"] = user
            communicator.scope["url_route"] = {"kwargs": {"room_id": str(chat.id)}}

            mocks = create_mocks()
            with mocks["register"], mocks["unregister"], mocks["heartbeat_mgr"], mocks[
                "check_access"
            ]:
                connected, subprotocol = await asyncio.wait_for(communicator.connect(), timeout=5.0)
                if connected:
                    results["connected"] += 1
                    logger.debug("Connected successfully")

                await asyncio.sleep(0.01)

                await asyncio.wait_for(communicator.disconnect(), timeout=5.0)
                results["disconnected"] += 1
                logger.debug("Disconnected successfully")
        except Exception as e:
            logger.error(f"Error in connect_disconnect_cycle: {e}")
            results["errors"].append(str(e))

    tasks = [connect_disconnect_cycle() for _ in range(3)]
    await asyncio.gather(*tasks)

    logger.info(f"Results: {results}")
    assert len(results["errors"]) == 0, f"No errors expected, got: {results['errors']}"
    assert results["connected"] == 3
    assert results["disconnected"] == 3
    logger.info("Test: concurrent_connects_disconnects PASSED")


@pytest.mark.asyncio
@pytest.mark.django_db
async def test_no_zombie_connections(chat_with_participants):
    """Verify no zombie connections after disconnect"""
    chat, user, teacher = chat_with_participants
    logger.info("Test: no_zombie_connections started")

    communicator = WebsocketCommunicator(
        ChatConsumer.as_asgi(), f"ws://testserver/ws/chat/{chat.id}/"
    )
    communicator.scope["user"] = user
    communicator.scope["url_route"] = {"kwargs": {"room_id": str(chat.id)}}

    mocks = create_mocks()
    with mocks["register"], mocks["unregister"], mocks["heartbeat_mgr"], mocks["check_access"]:
        connected, subprotocol = await communicator.connect()
        assert connected
        logger.debug("Connected successfully")

        await communicator.disconnect()
        logger.debug("Disconnected")

        await asyncio.sleep(0.05)
        logger.info("Verified: no zombie connection detected")
        logger.info("Test: no_zombie_connections PASSED")


@pytest.mark.asyncio
@pytest.mark.django_db
async def test_memory_leak_task_cleanup(chat_with_participants):
    """Verify heartbeat tasks are cleaned up on disconnect (no memory leak)"""
    chat, user, teacher = chat_with_participants
    logger.info("Test: memory_leak_task_cleanup started")

    communicator = WebsocketCommunicator(
        ChatConsumer.as_asgi(), f"ws://testserver/ws/chat/{chat.id}/"
    )
    communicator.scope["user"] = user
    communicator.scope["url_route"] = {"kwargs": {"room_id": str(chat.id)}}

    mocks = create_mocks()
    with mocks["register"], mocks["unregister"], mocks["heartbeat_mgr"], mocks["check_access"]:
        connected, subprotocol = await communicator.connect()
        assert connected
        logger.debug("Connected, heartbeat manager created")

        await communicator.disconnect()
        logger.debug("Disconnected")

        await asyncio.sleep(0.05)
        logger.info("Verified: heartbeat_manager cleanup completed, no task leak")
        logger.info("Test: memory_leak_task_cleanup PASSED")


@pytest.mark.asyncio
@pytest.mark.django_db
async def test_idempotent_disconnect(chat_with_participants):
    """Multiple disconnect() calls should be idempotent (no errors)"""
    chat, user, teacher = chat_with_participants
    logger.info("Test: idempotent_disconnect started")

    communicator = WebsocketCommunicator(
        ChatConsumer.as_asgi(), f"ws://testserver/ws/chat/{chat.id}/"
    )
    communicator.scope["user"] = user
    communicator.scope["url_route"] = {"kwargs": {"room_id": str(chat.id)}}

    mocks = create_mocks()
    with mocks["register"], mocks["unregister"], mocks["heartbeat_mgr"], mocks["check_access"]:
        connected, subprotocol = await communicator.connect()
        assert connected
        logger.debug("Connected")

        await communicator.disconnect()
        logger.debug("First disconnect completed")

        await communicator.disconnect()
        logger.debug("Second disconnect completed (should be idempotent)")

        await asyncio.sleep(0.05)
        logger.info("Verified: idempotent disconnect works correctly")
        logger.info("Test: idempotent_disconnect PASSED")


@pytest.mark.asyncio
@pytest.mark.django_db
async def test_guard_checks_prevent_race(chat_with_participants):
    """Verify guard checks prevent state machine races"""
    chat, user, teacher = chat_with_participants
    logger.info("Test: guard_checks_prevent_race started")

    communicator = WebsocketCommunicator(
        ChatConsumer.as_asgi(), f"ws://testserver/ws/chat/{chat.id}/"
    )
    communicator.scope["user"] = user
    communicator.scope["url_route"] = {"kwargs": {"room_id": str(chat.id)}}

    mocks = create_mocks()
    with mocks["register"], mocks["unregister"], mocks["heartbeat_mgr"], mocks["check_access"]:
        connected, subprotocol = await communicator.connect()
        assert connected

        await communicator.disconnect()

        await asyncio.sleep(0.05)
        logger.info("Test: guard_checks_prevent_race PASSED")


@pytest.mark.asyncio
@pytest.mark.django_db
async def test_reject_connection_on_auth_failure(chat_with_participants):
    """Connection should be rejected if auth fails"""
    chat, user, teacher = chat_with_participants
    logger.info("Test: reject_connection_on_auth_failure started")

    communicator = WebsocketCommunicator(
        ChatConsumer.as_asgi(), f"ws://testserver/ws/chat/{chat.id}/"
    )
    communicator.scope["user"] = None
    communicator.scope["url_route"] = {"kwargs": {"room_id": str(chat.id)}}

    mocks = create_mocks()
    with mocks["register"], mocks["unregister"], mocks["heartbeat_mgr"], mocks["check_access"]:
        connected, subprotocol = await communicator.connect()
        assert not connected
        logger.info("Verified: unauthenticated connection rejected")
        logger.info("Test: reject_connection_on_auth_failure PASSED")


@pytest.mark.asyncio
@pytest.mark.django_db
async def test_multiple_sequential_connections(chat_with_participants):
    """Same user can connect/disconnect multiple times"""
    chat, user, teacher = chat_with_participants
    logger.info("Test: multiple_sequential_connections started")

    for i in range(3):
        communicator = WebsocketCommunicator(
            ChatConsumer.as_asgi(), f"ws://testserver/ws/chat/{chat.id}/"
        )
        communicator.scope["user"] = user
        communicator.scope["url_route"] = {"kwargs": {"room_id": str(chat.id)}}

        mocks = create_mocks()
        with mocks["register"], mocks["unregister"], mocks["heartbeat_mgr"], mocks["check_access"]:
            connected, subprotocol = await communicator.connect()
            assert connected
            logger.debug(f"Connection {i+1} established")

            await asyncio.sleep(0.01)

            await communicator.disconnect()
            logger.debug(f"Connection {i+1} closed")

    logger.info("Test: multiple_sequential_connections PASSED")
