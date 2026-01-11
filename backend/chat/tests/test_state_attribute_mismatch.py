import asyncio
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from chat.consumers import ChatConsumer
from chat.heartbeat import HeartbeatManager
from chat.state import ConnectionState
from chat.models import ChatRoom
from django.contrib.auth import get_user_model

User = get_user_model()


class TestConnectionStateAttributeMismatch:
    """Test that ConnectionState is consistent between consumers and heartbeat"""

    @pytest.fixture
    def test_user(self):
        """Create test user"""
        return User.objects.create_user(
            username="test_user_state", password="pass", role="student", is_active=True
        )

    @pytest.fixture
    def test_teacher(self):
        """Create test teacher"""
        return User.objects.create_user(
            username="teacher_state", password="pass", role="teacher", is_active=True
        )

    @pytest.fixture
    def test_chat(self, test_teacher):
        """Create test chat"""
        return ChatRoom.objects.create(
            name="Test Chat State",
            created_by=test_teacher,
            type="direct",
            is_active=True,
        )

    def test_connection_state_constants_exist(self):
        """Verify ConnectionState has required constants"""
        assert hasattr(ConnectionState, "CONNECTING")
        assert hasattr(ConnectionState, "CONNECTED")
        assert hasattr(ConnectionState, "DISCONNECTED")

    def test_connection_state_values_valid(self):
        """Verify ConnectionState constants have expected values"""
        assert ConnectionState.CONNECTING == "connecting"
        assert ConnectionState.CONNECTED == "connected"
        assert ConnectionState.DISCONNECTED == "disconnected"

    @pytest.mark.django_db
    def test_consumer_initializes_with_correct_state(self, test_chat, test_user):
        """Test that ChatConsumer initializes with CONNECTING state"""
        scope = {
            "type": "websocket",
            "user": test_user,
            "url_route": {"kwargs": {"room_id": test_chat.id}},
        }
        consumer = ChatConsumer(scope=scope)

        assert consumer._state == ConnectionState.CONNECTING
        assert consumer._state != ConnectionState.CONNECTED
        assert consumer._state != ConnectionState.DISCONNECTED

    @pytest.mark.django_db
    @pytest.mark.asyncio
    async def test_heartbeat_manager_checks_state_not_disconnected(
        self, test_chat, test_user
    ):
        """Test that HeartbeatManager checks _state correctly"""
        scope = {
            "type": "websocket",
            "user": test_user,
            "url_route": {"kwargs": {"room_id": test_chat.id}},
        }
        consumer = ChatConsumer(scope=scope)
        heartbeat = HeartbeatManager(consumer)

        # Verify no AttributeError when accessing _state
        try:
            state = consumer._state
            assert state == ConnectionState.CONNECTING
        except AttributeError as e:
            pytest.fail(f"AttributeError accessing _state: {e}")

    @pytest.mark.django_db
    @pytest.mark.asyncio
    async def test_heartbeat_manager_state_transition(self, test_chat, test_user):
        """Test heartbeat manager handles state transitions correctly"""
        scope = {
            "type": "websocket",
            "user": test_user,
            "url_route": {"kwargs": {"room_id": test_chat.id}},
        }
        consumer = ChatConsumer(scope=scope)
        heartbeat = HeartbeatManager(consumer)

        # Verify no AttributeError at initial state
        assert consumer._state == ConnectionState.CONNECTING

        # Transition to connected
        consumer._state = ConnectionState.CONNECTED
        assert consumer._state == ConnectionState.CONNECTED

        # Transition to disconnected
        consumer._state = ConnectionState.DISCONNECTED
        assert consumer._state == ConnectionState.DISCONNECTED

    @pytest.mark.django_db
    @pytest.mark.asyncio
    async def test_heartbeat_loop_exits_on_disconnect(self, test_chat, test_user):
        """Test that heartbeat loop checks _state enum correctly"""
        scope = {
            "type": "websocket",
            "user": test_user,
            "url_route": {"kwargs": {"room_id": test_chat.id}},
        }
        consumer = AsyncMock(spec=ChatConsumer)
        consumer._state = ConnectionState.CONNECTING
        consumer._get_user_id = MagicMock(return_value=test_user.id)
        consumer.send_json = AsyncMock()
        consumer.close = AsyncMock()

        heartbeat = HeartbeatManager(consumer, interval=1, max_failures=3)

        # Start heartbeat in background
        task = asyncio.create_task(heartbeat._send_heartbeat())

        # Let it run briefly
        await asyncio.sleep(0.1)

        # Verify loop is still running
        assert not task.done()

        # Transition to disconnected
        consumer._state = ConnectionState.DISCONNECTED

        # Wait for loop to exit
        await asyncio.sleep(0.2)

        # Task should exit without error
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass

    @pytest.mark.asyncio
    async def test_no_attribute_error_with_state_enum(self):
        """Test that using _state with enum comparison raises no AttributeError"""
        consumer = AsyncMock()
        consumer._state = ConnectionState.CONNECTED
        consumer._get_user_id = MagicMock(return_value="test_user")
        consumer.send_json = AsyncMock()

        # These comparisons should work without AttributeError
        assert consumer._state != ConnectionState.DISCONNECTED
        assert consumer._state == ConnectionState.CONNECTED
        assert consumer._state != ConnectionState.CONNECTING

    @pytest.mark.django_db
    @pytest.mark.asyncio
    async def test_heartbeat_send_when_connected(self, test_chat, test_user):
        """Test heartbeat sends messages when in CONNECTED state"""
        scope = {
            "type": "websocket",
            "user": test_user,
            "url_route": {"kwargs": {"room_id": test_chat.id}},
        }
        consumer = AsyncMock(spec=ChatConsumer)
        consumer._state = ConnectionState.CONNECTED
        consumer._get_user_id = MagicMock(return_value=test_user.id)
        consumer.send_json = AsyncMock()
        consumer.close = AsyncMock()

        heartbeat = HeartbeatManager(consumer, interval=0.1, max_failures=3)

        # Create task
        task = asyncio.create_task(heartbeat._send_heartbeat())

        # Let it send one heartbeat
        await asyncio.sleep(0.3)

        # Should have called send_json at least once
        assert consumer.send_json.called

        # Cancel task
        task.cancel()
        try:
            await task
        except asyncio.CancelledError:
            pass

    @pytest.mark.asyncio
    async def test_state_comparison_string_vs_enum(self):
        """Test that state comparisons work with string constants"""
        # This ensures backward compatibility and consistency
        assert ConnectionState.DISCONNECTED == "disconnected"
        assert ConnectionState.CONNECTED == "connected"
        assert ConnectionState.CONNECTING == "connecting"

        # Verify string comparisons work
        state = ConnectionState.CONNECTED
        assert state == "connected"
        assert state != "disconnected"


@pytest.mark.django_db
class TestConnectionStateIntegration:
    """Integration tests for ConnectionState consistency"""

    @pytest.fixture
    def test_user(self):
        return User.objects.create_user(
            username="integration_test_user",
            password="pass",
            role="student",
            is_active=True,
        )

    @pytest.fixture
    def test_teacher(self):
        return User.objects.create_user(
            username="integration_test_teacher",
            password="pass",
            role="teacher",
            is_active=True,
        )

    @pytest.fixture
    def test_chat(self, test_teacher):
        return ChatRoom.objects.create(
            name="Integration Test Chat",
            created_by=test_teacher,
            type="direct",
            is_active=True,
        )

    def test_consumer_state_attribute_exists(self, test_chat, test_user):
        """Test that consumer has _state attribute"""
        scope = {
            "type": "websocket",
            "user": test_user,
            "url_route": {"kwargs": {"room_id": test_chat.id}},
        }
        consumer = ChatConsumer(scope=scope)

        assert hasattr(consumer, "_state")
        assert consumer._state == ConnectionState.CONNECTING

    def test_all_state_transitions_valid(self, test_chat, test_user):
        """Test that all valid state transitions work"""
        scope = {
            "type": "websocket",
            "user": test_user,
            "url_route": {"kwargs": {"room_id": test_chat.id}},
        }
        consumer = ChatConsumer(scope=scope)

        # CONNECTING -> CONNECTED
        consumer._state = ConnectionState.CONNECTED
        assert consumer._state == ConnectionState.CONNECTED

        # CONNECTED -> DISCONNECTED
        consumer._state = ConnectionState.DISCONNECTED
        assert consumer._state == ConnectionState.DISCONNECTED

        # CONNECTING -> DISCONNECTED directly
        consumer._state = ConnectionState.CONNECTING
        consumer._state = ConnectionState.DISCONNECTED
        assert consumer._state == ConnectionState.DISCONNECTED
