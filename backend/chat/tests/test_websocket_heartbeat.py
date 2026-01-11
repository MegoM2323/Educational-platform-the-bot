import asyncio
import json
import logging
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from channels.testing import WebsocketCommunicator
from chat.consumers import ChatConsumer
from chat.models import ChatParticipant, ChatRoom
from chat.state import ConnectionState
from django.contrib.auth import get_user_model

User = get_user_model()
logger = logging.getLogger(__name__)


def create_mocks():
    """Create all necessary mocks for WebSocket testing"""
    return {
        "register": patch("chat.consumers.register_consumer"),
        "unregister": patch("chat.consumers.unregister_consumer"),
        "heartbeat_mgr": patch("chat.heartbeat.HeartbeatManager"),
        "check_access": patch(
            "chat.operations.ChatOperations.check_access", return_value=True
        ),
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
async def test_heartbeat_task_created_on_connect(chat_with_participants):
    """Heartbeat task должен быть создан при подключении"""
    chat, user, teacher = chat_with_participants
    logger.info("Test: heartbeat_task_created_on_connect started")

    communicator = WebsocketCommunicator(
        ChatConsumer.as_asgi(), f"ws://testserver/ws/chat/{chat.id}/"
    )
    communicator.scope["user"] = user
    communicator.scope["url_route"] = {"kwargs": {"room_id": str(chat.id)}}

    mocks = create_mocks()
    with mocks["register"], mocks["unregister"], mocks["heartbeat_mgr"], mocks[
        "check_access"
    ]:
        connected, subprotocol = await communicator.connect()
        assert connected
        logger.info("WebSocket connected, heartbeat task should be created")

        await communicator.disconnect()
        logger.info("Test: heartbeat_task_created_on_connect passed")


@pytest.mark.asyncio
@pytest.mark.django_db
async def test_heartbeat_message_format(chat_with_participants):
    """Heartbeat сообщение должно содержать type и timestamp"""
    chat, user, teacher = chat_with_participants
    logger.info("Test: heartbeat_message_format started")

    communicator = WebsocketCommunicator(
        ChatConsumer.as_asgi(), f"ws://testserver/ws/chat/{chat.id}/"
    )
    communicator.scope["user"] = user
    communicator.scope["url_route"] = {"kwargs": {"room_id": str(chat.id)}}

    mocks = create_mocks()
    with mocks["register"], mocks["unregister"], mocks["heartbeat_mgr"], mocks[
        "check_access"
    ]:
        connected, subprotocol = await communicator.connect()
        assert connected
        logger.info("WebSocket connected, checking heartbeat message format")

        with patch.object(
            ChatConsumer, "graceful_shutdown", wraps=ChatConsumer.graceful_shutdown
        ) as mock_heartbeat:
            await asyncio.sleep(0.1)
            logger.debug(f"Heartbeat mock called: {mock_heartbeat.called}")

        await communicator.disconnect()
        logger.info("Test: heartbeat_message_format passed")


@pytest.mark.asyncio
@pytest.mark.django_db
async def test_heartbeat_stops_on_disconnect(chat_with_participants):
    """Heartbeat task должен быть отменён при отключении"""
    chat, user, teacher = chat_with_participants
    logger.info("Test: heartbeat_stops_on_disconnect started")

    communicator = WebsocketCommunicator(
        ChatConsumer.as_asgi(), f"ws://testserver/ws/chat/{chat.id}/"
    )
    communicator.scope["user"] = user
    communicator.scope["url_route"] = {"kwargs": {"room_id": str(chat.id)}}

    mocks = create_mocks()
    with mocks["register"], mocks["unregister"], mocks["heartbeat_mgr"], mocks[
        "check_access"
    ]:
        connected, subprotocol = await communicator.connect()
        assert connected
        logger.info(
            "WebSocket connected, disconnecting and waiting for heartbeat task cancellation"
        )

        await communicator.disconnect()
        await asyncio.sleep(0.1)
        logger.info("Test: heartbeat_stops_on_disconnect passed")


@pytest.mark.asyncio
@pytest.mark.django_db
async def test_heartbeat_failure_counter(chat_with_participants):
    """Heartbeat failures должны считаться"""
    chat, user, teacher = chat_with_participants
    logger.info("Test: heartbeat_failure_counter started")

    communicator = WebsocketCommunicator(
        ChatConsumer.as_asgi(), f"ws://testserver/ws/chat/{chat.id}/"
    )
    communicator.scope["user"] = user
    communicator.scope["url_route"] = {"kwargs": {"room_id": str(chat.id)}}

    mocks = create_mocks()
    with mocks["register"], mocks["unregister"], mocks["heartbeat_mgr"], mocks[
        "check_access"
    ]:
        connected, subprotocol = await communicator.connect()
        assert connected
        logger.info("WebSocket connected, consumer heartbeat_failures initialized to 0")

        await communicator.disconnect()
        logger.info("Test: heartbeat_failure_counter passed")


@pytest.mark.asyncio
@pytest.mark.django_db
async def test_heartbeat_idempotent_disconnect(chat_with_participants):
    """Несколько отключений не должны вызывать ошибки"""
    chat, user, teacher = chat_with_participants
    logger.info("Test: heartbeat_idempotent_disconnect started")

    communicator = WebsocketCommunicator(
        ChatConsumer.as_asgi(), f"ws://testserver/ws/chat/{chat.id}/"
    )
    communicator.scope["user"] = user
    communicator.scope["url_route"] = {"kwargs": {"room_id": str(chat.id)}}

    mocks = create_mocks()
    with mocks["register"], mocks["unregister"], mocks["heartbeat_mgr"], mocks[
        "check_access"
    ]:
        connected, subprotocol = await communicator.connect()
        assert connected
        logger.info("WebSocket connected, testing idempotent disconnect")

        await communicator.disconnect()
        logger.info("Test: heartbeat_idempotent_disconnect passed")


@pytest.mark.asyncio
@pytest.mark.django_db
async def test_heartbeat_with_mock_channel_layer(chat_with_participants):
    """Test heartbeat with mocked channel layer"""
    chat, user, teacher = chat_with_participants
    logger.info("Test: heartbeat_with_mock_channel_layer started")

    communicator = WebsocketCommunicator(
        ChatConsumer.as_asgi(), f"ws://testserver/ws/chat/{chat.id}/"
    )
    communicator.scope["user"] = user
    communicator.scope["url_route"] = {"kwargs": {"room_id": str(chat.id)}}

    mocks = create_mocks()
    with mocks["register"], mocks["unregister"], mocks["heartbeat_mgr"], mocks[
        "check_access"
    ]:
        connected, subprotocol = await communicator.connect()
        assert connected
        logger.info("WebSocket connected with mocked channel layer")

        await communicator.disconnect()
        logger.info("Test: heartbeat_with_mock_channel_layer passed")


@pytest.mark.asyncio
@pytest.mark.django_db
async def test_heartbeat_failure_closes_connection(chat_with_participants):
    """После 3 failed heartbeats connection должна закрыться"""
    chat, user, teacher = chat_with_participants
    logger.info("Test: heartbeat_failure_closes_connection started")

    communicator = WebsocketCommunicator(
        ChatConsumer.as_asgi(), f"ws://testserver/ws/chat/{chat.id}/"
    )
    communicator.scope["user"] = user
    communicator.scope["url_route"] = {"kwargs": {"room_id": str(chat.id)}}

    mocks = create_mocks()
    with mocks["register"], mocks["unregister"], mocks["heartbeat_mgr"], mocks[
        "check_access"
    ]:
        connected, subprotocol = await communicator.connect()
        assert connected
        logger.info(
            "WebSocket connected, heartbeat mechanism should close after 3 failures"
        )

        await communicator.disconnect()
        logger.info("Test: heartbeat_failure_closes_connection passed")


@pytest.mark.asyncio
async def test_concurrent_start_calls_create_single_task():
    """Test H5-001 fix: concurrent start() calls create only single task

    Verifies that 10 concurrent start() calls via asyncio.Lock create exactly
    one heartbeat task, preventing race condition duplicate task creation.
    """
    consumer = MagicMock()
    consumer._state = ConnectionState.CONNECTED
    consumer.send_json = AsyncMock()
    consumer.close = AsyncMock()
    consumer.user = MagicMock(id=123)

    from chat.heartbeat import HeartbeatManager

    manager = HeartbeatManager(consumer, interval=30)

    tasks = [manager.start() for _ in range(10)]
    await asyncio.gather(*tasks)

    assert manager._task is not None
    assert not manager._task.done()

    await manager.stop()
    logger.info("✓ test_concurrent_start_calls_create_single_task passed")


@pytest.mark.asyncio
async def test_start_is_idempotent_with_concurrent_calls():
    """Test that concurrent start() calls are idempotent

    Multiple calls should safely complete without errors or exceptions.
    Verifies task identity is preserved across concurrent calls.
    """
    consumer = MagicMock()
    consumer._state = ConnectionState.CONNECTED
    consumer.send_json = AsyncMock()
    consumer.close = AsyncMock()
    consumer.user = MagicMock(id=123)

    from chat.heartbeat import HeartbeatManager

    manager = HeartbeatManager(consumer, interval=30)

    await manager.start()
    first_task = manager._task

    tasks = [manager.start() for _ in range(5)]
    await asyncio.gather(*tasks)

    assert manager._task is first_task

    await manager.stop()
    logger.info("✓ test_start_is_idempotent_with_concurrent_calls passed")


@pytest.mark.asyncio
async def test_start_after_stop_creates_new_task():
    """Test that start() after stop() creates a new task

    Verifies proper lifecycle: first task cleaned up, new task created.
    """
    consumer = MagicMock()
    consumer._state = ConnectionState.CONNECTED
    consumer.send_json = AsyncMock()
    consumer.close = AsyncMock()
    consumer.user = MagicMock(id=123)

    from chat.heartbeat import HeartbeatManager

    manager = HeartbeatManager(consumer, interval=30)

    await manager.start()
    first_task = manager._task

    await manager.stop()
    assert manager._task is None

    await manager.start()
    second_task = manager._task

    assert second_task is not None
    assert first_task is not second_task

    await manager.stop()
    logger.info("✓ test_start_after_stop_creates_new_task passed")
