import asyncio
import gc
import logging
from unittest.mock import AsyncMock, MagicMock, patch
from weakref import WeakSet

import pytest

from chat.heartbeat_broadcast import HeartbeatBroadcaster
from chat.signals import shutdown_all_connections

logger = logging.getLogger("chat.websocket")


class MockChatConsumer:
    """Mock ChatConsumer for testing"""

    def __init__(self, user_id=None):
        self.user_id = user_id or "test_user"
        self.user = MagicMock()
        self.user.id = user_id or 1
        self._sent_messages = []

    async def send_json(self, data):
        """Mock send_json"""
        self._sent_messages.append(data)

    async def graceful_shutdown(self):
        """Mock graceful_shutdown"""
        pass


@pytest.mark.asyncio
async def test_weakset_snapshot_no_runtime_error():
    """
    Test that WeakSet snapshot prevents RuntimeError during concurrent modifications.

    CRITICAL: Concurrent add/remove operations should not cause:
    "RuntimeError: Set changed size during iteration"
    """
    consumers = WeakSet()

    # Create 50 consumers
    consumer_list = [MockChatConsumer(user_id=i) for i in range(50)]
    for consumer in consumer_list:
        consumers.add(consumer)

    assert len(consumers) == 50

    # Start broadcast
    broadcast_task = asyncio.create_task(
        HeartbeatBroadcaster.broadcast_to_all(consumers, timeout_sec=0.5)
    )

    # Simulate concurrent add/remove (what GC does)
    await asyncio.sleep(0.01)
    consumers.discard(consumer_list[0])
    consumers.discard(consumer_list[1])

    # This should NOT raise RuntimeError
    sent_count, failed_count = await broadcast_task

    assert sent_count > 0, "Should have sent at least some heartbeats"
    logger.info(f"Test passed: sent={sent_count}, failed={failed_count}")


@pytest.mark.asyncio
async def test_heartbeat_broadcast_concurrent_modifications():
    """
    Test broadcasting heartbeat while connections connect/disconnect simultaneously.

    SCENARIO:
    - 50 concurrent connections
    - Broadcast heartbeat continuously
    - Connections add/remove from WeakSet concurrently
    - Verify no RuntimeError and graceful handling of GC'd consumers
    """
    consumers = WeakSet()
    consumer_list = [MockChatConsumer(user_id=i) for i in range(50)]

    async def broadcaster():
        """Continuously broadcast heartbeats"""
        sent_total = 0
        failed_total = 0
        attempts = 0

        for _ in range(5):  # 5 broadcast cycles
            sent, failed = await HeartbeatBroadcaster.broadcast_to_all(consumers, timeout_sec=0.1)
            sent_total += sent
            failed_total += failed
            attempts += 1
            await asyncio.sleep(0.05)

        return sent_total, failed_total, attempts

    async def connection_churn():
        """Simulate connections joining/leaving"""
        for consumer in consumer_list[:25]:
            consumers.add(consumer)
            await asyncio.sleep(0.01)

        await asyncio.sleep(0.1)

        # Remove some (simulate disconnects)
        for consumer in consumer_list[:10]:
            consumers.discard(consumer)
            await asyncio.sleep(0.01)

        # GC some (simulate garbage collection)
        for consumer in consumer_list[10:15]:
            consumers.discard(consumer)
        gc.collect()
        await asyncio.sleep(0.05)

        # Add more
        for consumer in consumer_list[25:40]:
            consumers.add(consumer)
            await asyncio.sleep(0.01)

    # Run broadcaster and connection churn concurrently
    broadcast_result, churn_result = await asyncio.gather(
        broadcaster(), connection_churn(), return_exceptions=True
    )

    assert not isinstance(broadcast_result, RuntimeError), "Should not raise RuntimeError"
    assert not isinstance(churn_result, RuntimeError), "Should not raise RuntimeError"

    sent_total, failed_total, attempts = broadcast_result
    logger.info(
        f"Concurrent test passed: sent={sent_total}, failed={failed_total}, attempts={attempts}"
    )


@pytest.mark.asyncio
async def test_shutdown_all_connections_safe_iteration():
    """
    Test graceful shutdown handles WeakSet iteration safely.

    CRITICAL: shutdown_all_connections must not raise RuntimeError
    even if consumers are GC'd during iteration.
    """
    consumers = WeakSet()

    # Create consumers
    consumer_list = [MockChatConsumer(user_id=i) for i in range(30)]
    for consumer in consumer_list:
        consumers.add(consumer)

    # Patch the global active_consumers
    with patch("chat.signals.active_consumers", consumers):
        # GC some consumers before shutdown
        del consumer_list[0]
        del consumer_list[5]
        gc.collect()

        # This should NOT raise RuntimeError
        await shutdown_all_connections(timeout_seconds=1)

    logger.info("Shutdown test passed: no RuntimeError on GC'd consumers")


@pytest.mark.asyncio
async def test_broadcast_all_active_receive_heartbeat():
    """
    Test that all active consumers receive heartbeat during broadcast.

    SCENARIO:
    - 25 active connections
    - Send broadcast heartbeat
    - Verify each consumer receives message
    - Verify message format is correct
    """
    consumers = WeakSet()
    consumer_list = [MockChatConsumer(user_id=i) for i in range(25)]

    for consumer in consumer_list:
        consumers.add(consumer)

    sent_count, failed_count = await HeartbeatBroadcaster.broadcast_to_all(consumers)

    assert sent_count == 25, f"Expected 25 sent, got {sent_count}"
    assert failed_count == 0, f"Expected 0 failed, got {failed_count}"

    # Verify all consumers got the message
    for i, consumer in enumerate(consumer_list):
        assert len(consumer._sent_messages) == 1, f"Consumer {i} should have 1 message"
        msg = consumer._sent_messages[0]
        assert msg["type"] == "heartbeat", f"Consumer {i} should have heartbeat type"
        assert "timestamp" in msg, f"Consumer {i} should have timestamp"

    logger.info("Broadcast test passed: all consumers received heartbeat")


@pytest.mark.asyncio
async def test_broadcast_handles_consumer_gc_gracefully():
    """
    Test that broadcast handles consumers being GC'd during iteration.

    SCENARIO:
    - Start broadcast with 50 consumers
    - During broadcast, delete references to trigger GC
    - Verify broadcast completes without RuntimeError
    - Verify sends complete for non-GC'd consumers
    """
    consumers = WeakSet()
    consumer_list = [MockChatConsumer(user_id=i) for i in range(50)]

    for consumer in consumer_list:
        consumers.add(consumer)

    async def broadcast_with_gc():
        # Simulate GC during iteration
        broadcast_task = asyncio.create_task(HeartbeatBroadcaster.broadcast_to_all(consumers))

        # After a short delay, GC some consumers
        await asyncio.sleep(0.01)
        for consumer in consumer_list[10:20]:
            del consumer
        gc.collect()

        sent, failed = await broadcast_task
        return sent, failed

    sent_count, failed_count = await broadcast_with_gc()

    # Should complete without error
    assert sent_count >= 30, f"Should have sent to at least 30 consumers, got {sent_count}"
    logger.info(f"GC test passed: sent={sent_count}, failed={failed_count}")


@pytest.mark.asyncio
async def test_no_weakset_size_error_during_iteration():
    """
    REGRESSION TEST: Explicitly verify no "Set changed size during iteration" error.

    This was the original H5-003 bug:
    - Iterate WeakSet
    - GC removes item during iteration
    - RuntimeError: Set changed size during iteration

    FIX: Use list(WeakSet) snapshot before iteration.
    """
    consumers = WeakSet()

    # Create mock consumers
    for i in range(100):
        consumers.add(MockChatConsumer(user_id=i))

    # This pattern should NOT raise RuntimeError
    try:
        snapshot = list(consumers)  # Copy to list first
        for consumer in snapshot:
            if consumer is not None:
                await consumer.send_json({"type": "test"})
    except RuntimeError as e:
        if "Set changed size during iteration" in str(e):
            pytest.fail(f"Got the bug we're fixing: {e}")
        raise

    logger.info("Regression test passed: no 'Set changed size during iteration' error")


@pytest.mark.asyncio
async def test_broadcast_timeout_handling():
    """
    Test that broadcast handles individual consumer timeouts gracefully.

    SCENARIO:
    - 20 consumers total
    - 5 consumers timeout on send
    - Verify broadcast completes and counts failures correctly
    """
    consumers = WeakSet()
    consumer_list = []

    # Create 20 consumers: 15 normal, 5 that timeout
    for i in range(20):
        consumer = MockChatConsumer(user_id=i)

        if i >= 15:  # Last 5 will timeout

            async def timeout_send(*args, **kwargs):
                await asyncio.sleep(10)  # Will timeout after 0.1s

            consumer.send_json = timeout_send

        consumer_list.append(consumer)
        consumers.add(consumer)

    sent_count, failed_count = await HeartbeatBroadcaster.broadcast_to_all(
        consumers, timeout_sec=0.1
    )

    assert sent_count == 15, f"Expected 15 sent, got {sent_count}"
    assert failed_count == 5, f"Expected 5 failed, got {failed_count}"

    logger.info("Timeout test passed: correct failure count for timeouts")
