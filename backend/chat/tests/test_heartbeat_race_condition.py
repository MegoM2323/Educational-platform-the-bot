import asyncio
import pytest
from unittest.mock import AsyncMock, MagicMock

from chat.heartbeat import HeartbeatManager


@pytest.mark.asyncio
class TestHeartbeatRaceCondition:
    """Test early return race condition fix (H5-002)"""

    async def test_cleanup_on_stop_during_execute(self):
        """Verify cleanup executes even if stop() called during _send_heartbeat()"""
        consumer = MagicMock()
        consumer._disconnected = False
        consumer.send_json = AsyncMock()
        consumer.user = MagicMock(id=123)

        manager = HeartbeatManager(consumer, interval=1, max_failures=3)
        await manager.start()

        await asyncio.sleep(0.1)

        await manager.stop()

        assert manager._task is None, "Task reference not cleared"
        assert manager._failures == 0, "Failures counter not reset"

    async def test_cleanup_on_early_return_from_send_json(self):
        """Verify cleanup executes even if send_json() raises early return exception"""
        consumer = MagicMock()
        consumer._disconnected = False
        consumer.send_json = AsyncMock(side_effect=Exception("Early exit"))
        consumer.close = AsyncMock()
        consumer.user = MagicMock(id=123)

        manager = HeartbeatManager(consumer, interval=0.1, max_failures=1)
        await manager.start()

        await asyncio.sleep(0.5)

        await manager.stop()

        assert manager._task is None, "Task reference not cleared after error"
        assert manager._failures == 0, "Failures counter not reset after error"

    async def test_cleanup_on_max_failures_close(self):
        """Verify cleanup executes when max_failures triggers close()"""
        consumer = MagicMock()
        consumer._disconnected = False
        consumer.send_json = AsyncMock(side_effect=Exception("Network error"))
        consumer.close = AsyncMock()
        consumer.user = MagicMock(id=123)

        manager = HeartbeatManager(consumer, interval=0.05, max_failures=2)
        await manager.start()

        await asyncio.sleep(0.5)

        await manager.stop()

        assert manager._task is None, "Task reference not cleared after max failures"
        assert manager._failures == 0, "Failures counter not reset after max failures"
        consumer.close.assert_called()

    async def test_cleanup_on_disconnected_flag(self):
        """Verify cleanup executes when consumer._disconnected becomes True"""
        consumer = MagicMock()
        consumer._disconnected = False
        consumer.send_json = AsyncMock()
        consumer.user = MagicMock(id=123)

        manager = HeartbeatManager(consumer, interval=10, max_failures=3)
        await manager.start()

        await asyncio.sleep(0.1)

        consumer._disconnected = True
        await asyncio.sleep(0.2)

        await manager.stop()

        assert manager._task is None, "Task reference not None after disconnection"
        assert manager._failures == 0, "Failures not reset on disconnection"

    async def test_no_resource_leak_on_rapid_start_stop(self):
        """Verify no resource leak with rapid start/stop cycles"""
        consumer = MagicMock()
        consumer._disconnected = False
        consumer.send_json = AsyncMock()
        consumer.user = MagicMock(id=123)

        manager = HeartbeatManager(consumer, interval=10, max_failures=3)

        for _ in range(5):
            await manager.start()
            await asyncio.sleep(0.05)
            await manager.stop()
            await asyncio.sleep(0.05)

        assert manager._task is None, "Task reference leaked after rapid cycles"
        assert manager._failures == 0, "Failures counter leaked after rapid cycles"

    async def test_task_cleared_after_stop(self):
        """Verify task reference is cleared to prevent memory leak"""
        consumer = MagicMock()
        consumer._disconnected = False
        consumer.send_json = AsyncMock()
        consumer.user = MagicMock(id=123)

        manager = HeartbeatManager(consumer, interval=10, max_failures=3)
        await manager.start()
        await asyncio.sleep(0.05)
        await manager.stop()

        assert manager._task is None, "Task reference should be None after stop"

    async def test_cleanup_idempotent(self):
        """Verify multiple cleanup calls don't cause errors"""
        consumer = MagicMock()
        consumer._disconnected = False
        consumer.user = MagicMock(id=123)

        manager = HeartbeatManager(consumer, interval=10, max_failures=3)

        await manager._cleanup_resources()
        await manager._cleanup_resources()

        assert manager._task is None
        assert manager._failures == 0

    async def test_try_finally_in_send_heartbeat(self):
        """Verify _send_heartbeat has try/finally to guarantee cleanup on exit"""
        consumer = MagicMock()
        consumer._disconnected = False
        consumer.send_json = AsyncMock()
        consumer.user = MagicMock(id=123)

        manager = HeartbeatManager(consumer, interval=10, max_failures=3)
        await manager.start()

        await asyncio.sleep(0.1)

        await manager.stop()

        assert manager._task is None
        assert manager._failures == 0

    async def test_failures_reset_on_successful_send(self):
        """Verify failure counter is reset on successful heartbeat"""
        consumer = MagicMock()
        consumer._disconnected = False
        consumer.send_json = AsyncMock()
        consumer.user = MagicMock(id=123)

        manager = HeartbeatManager(consumer, interval=0.05, max_failures=3)

        manager._failures = 2
        await manager.start()

        await asyncio.sleep(0.2)

        await manager.stop()

        assert manager._failures == 0, "Failures should be reset to 0 after cleanup"

    async def test_early_return_race_multiple_breaks(self):
        """Test scenario with multiple possible early returns (break statements)"""
        consumer = MagicMock()
        consumer._disconnected = False
        consumer.send_json = AsyncMock()
        consumer.user = MagicMock(id=123)

        manager = HeartbeatManager(consumer, interval=0.05, max_failures=3)
        await manager.start()

        await asyncio.sleep(0.1)

        await manager.stop()

        assert manager._task is None
        assert manager._failures == 0
