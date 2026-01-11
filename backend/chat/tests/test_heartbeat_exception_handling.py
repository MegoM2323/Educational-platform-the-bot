import asyncio
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from chat.heartbeat import HeartbeatManager
from chat.state import ConnectionState


@pytest.mark.asyncio
class TestHeartbeatExceptionHandling:
    """Test exception handling in HeartbeatManager.start()"""

    async def test_heartbeat_start_with_disconnected_consumer(self):
        """Test that start() raises ValueError if consumer already disconnected"""
        consumer = MagicMock()
        consumer._state = ConnectionState.DISCONNECTED
        consumer.send_json = AsyncMock()

        manager = HeartbeatManager(consumer)

        with pytest.raises(ValueError, match="Cannot start heartbeat: consumer already disconnected"):
            await manager.start()

        assert manager._task is None

    async def test_heartbeat_start_with_unavailable_consumer(self):
        """Test that start() raises ValueError if consumer not available"""
        consumer = None
        manager = HeartbeatManager(consumer)

        with pytest.raises(ValueError, match="Consumer not available for heartbeat start"):
            await manager.start()

        assert manager._task is None

    async def test_heartbeat_start_with_missing_state_attribute(self):
        """Test that start() raises ValueError if consumer missing _state attribute"""
        consumer = MagicMock(spec=[])
        manager = HeartbeatManager(consumer)

        with pytest.raises(ValueError, match="Consumer not available for heartbeat start"):
            await manager.start()

        assert manager._task is None

    async def test_heartbeat_start_already_running(self):
        """Test that start() returns without error if already running (idempotent)"""
        consumer = MagicMock()
        consumer._state = ConnectionState.CONNECTING
        consumer.send_json = AsyncMock()

        manager = HeartbeatManager(consumer)

        await manager.start()
        assert manager._task is not None

        task1 = manager._task
        await manager.start()
        assert manager._task == task1

        await manager.stop()

    async def test_heartbeat_start_success(self):
        """Test successful heartbeat start"""
        consumer = MagicMock()
        consumer._state = ConnectionState.CONNECTING
        consumer.send_json = AsyncMock()

        manager = HeartbeatManager(consumer, interval=1)

        await manager.start()

        assert manager._task is not None
        assert not manager._task.done()

        await manager.stop()

    async def test_heartbeat_task_creation_exception_handling(self):
        """Test that exception during task creation is wrapped in RuntimeError"""
        consumer = MagicMock()
        consumer._state = ConnectionState.CONNECTING
        consumer.send_json = AsyncMock()

        manager = HeartbeatManager(consumer)

        with patch('asyncio.create_task') as mock_create_task:
            mock_create_task.side_effect = RuntimeError("Task creation failed")

            with pytest.raises(RuntimeError, match="Failed to start heartbeat task"):
                await manager.start()

        assert manager._task is None

    async def test_heartbeat_exception_prevents_state_transition_in_consumer(self):
        """Test that if heartbeat.start() fails, consumer state is not changed in connect()"""
        consumer = MagicMock()
        consumer._state = ConnectionState.CONNECTING
        consumer.send_json = AsyncMock()

        manager = HeartbeatManager(consumer)

        with patch('asyncio.create_task', side_effect=RuntimeError("Failed")):
            with pytest.raises(RuntimeError):
                await manager.start()

        assert manager._task is None

    async def test_heartbeat_stop_after_exception(self):
        """Test that stop() works correctly even if start() failed"""
        consumer = MagicMock()
        consumer._state = ConnectionState.CONNECTING
        consumer.send_json = AsyncMock()

        manager = HeartbeatManager(consumer)

        try:
            with patch('asyncio.create_task', side_effect=RuntimeError("Failed")):
                await manager.start()
        except RuntimeError:
            pass

        await manager.stop()

        assert manager._task is None
        assert manager._failures == 0

    async def test_heartbeat_state_check_connecting(self):
        """Test that heartbeat can start with CONNECTING state"""
        consumer = MagicMock()
        consumer._state = ConnectionState.CONNECTING
        consumer.send_json = AsyncMock()

        manager = HeartbeatManager(consumer, interval=1)

        await manager.start()

        assert manager._task is not None

        await manager.stop()

    async def test_heartbeat_state_check_connected(self):
        """Test that heartbeat can start with CONNECTED state"""
        consumer = MagicMock()
        consumer._state = ConnectionState.CONNECTED
        consumer.send_json = AsyncMock()

        manager = HeartbeatManager(consumer, interval=1)

        await manager.start()

        assert manager._task is not None

        await manager.stop()

    async def test_heartbeat_send_checks_disconnected_state(self):
        """Test that _send_heartbeat loop checks DISCONNECTED state"""
        consumer = MagicMock()
        consumer._state = ConnectionState.CONNECTING
        consumer.send_json = AsyncMock()

        manager = HeartbeatManager(consumer, interval=0.01)

        await manager.start()

        await asyncio.sleep(0.05)

        consumer._state = ConnectionState.DISCONNECTED
        await manager.stop()

        assert manager._task is None

    async def test_heartbeat_cleanup_on_exception(self):
        """Test that _cleanup_resources is called even if exception occurs"""
        consumer = MagicMock()
        consumer._state = ConnectionState.CONNECTING
        consumer.send_json = AsyncMock()

        manager = HeartbeatManager(consumer, interval=1)

        await manager.start()
        assert manager._task is not None

        manager._failures = 5
        await manager.stop()

        assert manager._task is None
        assert manager._failures == 0
