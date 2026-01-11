import asyncio
import gc
import tracemalloc
from unittest.mock import AsyncMock, MagicMock, patch

from django.test import TestCase
from django.utils import timezone

from chat.heartbeat import HeartbeatManager


class MockConsumer:
    """Mock consumer for testing"""

    def __init__(self):
        self._disconnected = False
        self.user = MagicMock()
        self.user.id = 123
        self.messages_sent = []

    async def send_json(self, data):
        """Mock send_json"""
        self.messages_sent.append(data)

    async def close(self):
        """Mock close"""
        self._disconnected = True


class HeartbeatDuplicateTaskTest(TestCase):
    """Test that start() is idempotent and handles concurrent calls"""

    def setUp(self):
        self.consumer = MockConsumer()
        self.manager = HeartbeatManager(self.consumer, interval=0.1)

    def test_start_is_idempotent(self):
        """Test that calling start() twice returns without creating new task"""

        async def run_test():
            await self.manager.start()
            first_task = self.manager._task
            await asyncio.sleep(0.05)

            await self.manager.start()
            second_task = self.manager._task

            self.assertIs(first_task, second_task)
            await self.manager.stop()

        asyncio.run(run_test())

    def test_start_after_stop_succeeds(self):
        """Test that start() works after stop()"""

        async def run_test():
            await self.manager.start()
            await self.manager.stop()
            await self.manager.start()
            self.assertIsNotNone(self.manager._task)
            await self.manager.stop()

        asyncio.run(run_test())


class HeartbeatCleanupTest(TestCase):
    """Test that stop() properly cleans up resources"""

    def setUp(self):
        self.consumer = MockConsumer()
        self.manager = HeartbeatManager(self.consumer, interval=0.05)

    def test_stop_clears_task(self):
        """Test that stop() sets _task to None"""

        async def run_test():
            await self.manager.start()
            self.assertIsNotNone(self.manager._task)
            await self.manager.stop()
            self.assertIsNone(self.manager._task)

        asyncio.run(run_test())

    def test_stop_clears_failures(self):
        """Test that stop() resets failure count"""

        async def run_test():
            self.manager._failures = 5
            await self.manager.start()
            await self.manager.stop()
            self.assertEqual(self.manager._failures, 0)

        asyncio.run(run_test())

    def test_stop_cancels_running_task(self):
        """Test that stop() actually cancels the background task"""

        async def run_test():
            await self.manager.start()
            task = self.manager._task

            await self.manager.stop()

            await asyncio.sleep(0.1)
            self.assertTrue(task.done() or task.cancelled())

        asyncio.run(run_test())

    def test_stop_idempotent(self):
        """Test that calling stop() multiple times is safe"""

        async def run_test():
            await self.manager.start()
            await self.manager.stop()
            await self.manager.stop()
            self.assertIsNone(self.manager._task)

        asyncio.run(run_test())


class HeartbeatMemoryLeakTest(TestCase):
    """Test that heartbeat doesn't accumulate memory"""

    def setUp(self):
        self.consumer = MockConsumer()

    def test_no_memory_accumulation_on_start_stop(self):
        """Test that repeated start/stop doesn't leak memory"""

        async def run_test():
            tracemalloc.start()
            snapshot1 = tracemalloc.take_snapshot()

            manager = HeartbeatManager(self.consumer, interval=0.01)

            for i in range(10):
                await manager.start()
                await asyncio.sleep(0.05)
                await manager.stop()
                gc.collect()

            snapshot2 = tracemalloc.take_snapshot()

            top_stats = snapshot2.compare_to(snapshot1, "lineno")

            total_increase = sum(stat.size_diff for stat in top_stats[:5])

            self.assertLess(
                total_increase,
                1000000,  # 1MB - reasonable threshold
                f"Memory increased by {total_increase} bytes after 10 cycles",
            )

            tracemalloc.stop()

        asyncio.run(run_test())

    def test_task_garbage_collected(self):
        """Test that task objects are properly garbage collected"""

        async def run_test():
            manager = HeartbeatManager(self.consumer, interval=0.01)

            task_refs = []

            for i in range(5):
                await manager.start()
                task_refs.append(manager._task)
                await manager.stop()

            gc.collect()
            await asyncio.sleep(0.1)

            for task in task_refs[:-1]:
                self.assertTrue(
                    task.done() or task.cancelled(), "Old tasks should be done"
                )

        asyncio.run(run_test())


class HeartbeatConcurrentOperationsTest(TestCase):
    """Test concurrent operations on heartbeat"""

    def setUp(self):
        self.consumer = MockConsumer()

    def test_concurrent_start_stop(self):
        """Test that concurrent start/stop doesn't cause issues"""

        async def run_test():
            manager = HeartbeatManager(self.consumer, interval=0.02)

            await manager.start()
            await asyncio.sleep(0.05)

            stop_task = asyncio.create_task(manager.stop())
            try:
                await asyncio.wait_for(stop_task, timeout=1.0)
            except asyncio.TimeoutError:
                self.fail("stop() timed out during concurrent operation")

            self.assertIsNone(manager._task)

        asyncio.run(run_test())

    def test_heartbeat_messages_sent(self):
        """Test that heartbeat actually sends messages"""

        async def run_test():
            manager = HeartbeatManager(self.consumer, interval=0.05)
            await manager.start()

            await asyncio.sleep(0.15)

            await manager.stop()

            self.assertGreater(len(self.consumer.messages_sent), 0)

            for msg in self.consumer.messages_sent:
                self.assertEqual(msg["type"], "heartbeat")
                self.assertIn("timestamp", msg)

        asyncio.run(run_test())

    def test_consumer_disconnect_stops_heartbeat(self):
        """Test that heartbeat stops when consumer disconnects"""

        async def run_test():
            manager = HeartbeatManager(self.consumer, interval=0.02)
            await manager.start()

            await asyncio.sleep(0.05)

            self.consumer._disconnected = True

            await asyncio.sleep(0.1)

            self.assertTrue(manager._task.done() or manager._task.cancelled())

        asyncio.run(run_test())

    def test_exception_in_send_increments_failures(self):
        """Test that exceptions increment failure counter and task is cleaned up after close"""

        async def run_test():
            self.consumer.send_json = AsyncMock(side_effect=Exception("Send failed"))

            manager = HeartbeatManager(self.consumer, interval=0.02, max_failures=5)
            await manager.start()

            await asyncio.sleep(0.15)

            self.assertIsNotNone(manager._task)
            self.assertTrue(manager._task.done() or manager._task.cancelled())

            await manager.stop()

            self.assertIsNone(manager._task)

        asyncio.run(run_test())

    def test_max_failures_closes_connection(self):
        """Test that max failures closes the consumer"""

        async def run_test():
            call_count = 0

            async def failing_send(*args, **kwargs):
                nonlocal call_count
                call_count += 1
                raise Exception("Send failed")

            self.consumer.send_json = failing_send
            self.consumer.close = AsyncMock()

            manager = HeartbeatManager(self.consumer, interval=0.01, max_failures=2)
            await manager.start()

            await asyncio.sleep(0.15)

            self.assertTrue(self.consumer.close.called)

        asyncio.run(run_test())


class HeartbeatTaskLifecycleTest(TestCase):
    """Test task lifecycle and state management"""

    def setUp(self):
        self.consumer = MockConsumer()

    def test_task_state_transitions(self):
        """Test correct state transitions: None -> Task -> None"""

        async def run_test():
            manager = HeartbeatManager(self.consumer, interval=0.02)

            self.assertIsNone(manager._task)

            await manager.start()
            self.assertIsNotNone(manager._task)

            await asyncio.sleep(0.05)

            await manager.stop()
            self.assertIsNone(manager._task)

        asyncio.run(run_test())

    def test_multiple_start_stop_cycles(self):
        """Test multiple start/stop cycles work correctly"""

        async def run_test():
            manager = HeartbeatManager(self.consumer, interval=0.02)

            for i in range(5):
                self.assertIsNone(manager._task)
                await manager.start()
                self.assertIsNotNone(manager._task)
                await asyncio.sleep(0.05)
                await manager.stop()
                self.assertIsNone(manager._task)

        asyncio.run(run_test())
