import asyncio
import logging
import weakref

from django.utils import timezone
from chat.state import ConnectionState

logger = logging.getLogger("chat.websocket")


class HeartbeatManager:
    """Manage periodic heartbeat for WebSocket connection

    Sends periodic ping to detect stale connections and trigger client keepalive.
    """

    def __init__(self, consumer, interval=30, max_failures=3):
        """Initialize heartbeat manager

        Args:
            consumer: ChatConsumer instance
            interval: Seconds between heartbeats (default 30)
            max_failures: Max failures before closing connection (default 3)
        """
        self._consumer_ref = weakref.ref(consumer)
        self.interval = interval
        self.max_failures = max_failures
        self._task = None
        self._failures = 0
        self._start_lock = asyncio.Lock()

    @property
    def consumer(self):
        """Get consumer from weak reference

        Raises:
            RuntimeError: If consumer was garbage collected
        """
        consumer = self._consumer_ref()
        if consumer is None:
            raise RuntimeError("Consumer was garbage collected")
        return consumer

    async def start(self):
        """Start heartbeat task with double-start protection and state validation

        Validates consumer state before starting to prevent inconsistent state.
        Uses asyncio.Lock to serialize concurrent start() calls.
        Multiple concurrent calls safely return without creating duplicate tasks.

        Raises:
            ValueError: If consumer not available or already disconnected
            RuntimeError: If task creation fails
        """
        consumer = self._consumer_ref()
        if not consumer or not hasattr(consumer, "_state"):
            raise ValueError("Consumer not available for heartbeat start")

        if consumer._state == ConnectionState.DISCONNECTED:
            raise ValueError("Cannot start heartbeat: consumer already disconnected")

        async with self._start_lock:
            if self._task is not None and not self._task.done():
                return

            if self._task is not None:
                self._task = None

            try:
                self._task = asyncio.create_task(self._send_heartbeat())
                await asyncio.sleep(0)
            except Exception as e:
                self._task = None
                raise RuntimeError(f"Failed to start heartbeat task: {e}") from e

    async def stop(self):
        """Stop heartbeat task gracefully

        Uses try/finally to guarantee cleanup even if early returns or exceptions
        occur during _send_heartbeat execution (race condition prevention - H5-002).
        """
        try:
            if self._task and not self._task.done():
                self._task.cancel()
                try:
                    await self._task
                except asyncio.CancelledError:
                    pass
                except Exception as e:
                    logger.warning(f"Error cancelling heartbeat task: {e}")
        finally:
            await self._cleanup_resources()

    async def _cleanup_resources(self):
        """Cleanup all resources allocated by heartbeat manager

        Guaranteed to execute even if early returns or exceptions occur.
        Clears task reference, failure counter to prevent resource leaks.
        """
        self._task = None
        self._failures = 0

    async def _send_heartbeat(self):
        """Periodic ping for detection of stale connections

        Uses try/finally to guarantee cleanup on any exit path (early returns,
        exceptions, or cancellation) - prevents resource leaks.
        """
        try:
            while True:
                consumer = self._consumer_ref()
                if not consumer or consumer._state == ConnectionState.DISCONNECTED:
                    break
                try:
                    await asyncio.sleep(self.interval)
                    consumer = self._consumer_ref()
                    if not consumer or consumer._state == ConnectionState.DISCONNECTED:
                        break
                    await consumer.send_json(
                        {
                            "type": "heartbeat",
                            "timestamp": timezone.now().isoformat(),
                        }
                    )
                    self._failures = 0
                except asyncio.CancelledError:
                    user_id = self._get_user_id()
                    logger.debug(f"Heartbeat task cancelled for user {user_id}")
                    break
                except Exception as e:
                    self._failures += 1
                    user_id = self._get_user_id()
                    if self._failures >= self.max_failures:
                        logger.warning(
                            f"Heartbeat failed {self._failures} times for user {user_id}, "
                            f"closing connection"
                        )
                        consumer = self._consumer_ref()
                        if consumer:
                            try:
                                await consumer.close()
                            except Exception as close_error:
                                logger.warning(
                                    f"Error closing connection after heartbeat failure: {close_error} (user={user_id})"
                                )
                        break
                    logger.warning(
                        f"Heartbeat failed (attempt {self._failures}/{self.max_failures}) for user {user_id}: {e}"
                    )
        finally:
            await self._cleanup_resources()

    def _get_user_id(self):
        """Safe user_id extraction for logging"""
        consumer = self._consumer_ref()
        if not consumer:
            return "unknown"
        user = getattr(consumer, "user", None)
        return user.id if user else "unknown"
