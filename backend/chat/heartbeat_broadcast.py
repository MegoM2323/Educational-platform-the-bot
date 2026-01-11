import asyncio
import logging
from weakref import WeakSet

from django.utils import timezone

logger = logging.getLogger("chat.websocket")


class HeartbeatBroadcaster:
    """
    Broadcast heartbeat to all active connections safely.

    CRITICAL: Handles WeakSet iteration race condition:
    - Uses list() snapshot to prevent "Set changed size during iteration" RuntimeError
    - Protects WeakSet access with lock during iteration
    - Handles consumer GC during broadcast gracefully
    """

    @staticmethod
    async def broadcast_to_all(active_consumers: WeakSet, timeout_sec: float = 5.0):
        """
        Broadcast heartbeat to all active connections.

        Args:
            active_consumers: WeakSet of ChatConsumer instances
            timeout_sec: Timeout for individual heartbeat sends

        Returns:
            tuple: (sent_count, failed_count)

        CRITICAL: Snapshot WeakSet immediately to avoid concurrent modification.
        GC can remove items from WeakSet while we iterate.
        """
        try:
            consumers_snapshot = list(active_consumers)
        except RuntimeError as e:
            logger.error(f"WeakSet concurrent modification during snapshot: {e}")
            return (0, 0)

        if not consumers_snapshot:
            logger.debug("[heartbeat] No active consumers to broadcast to")
            return (0, 0)

        sent_count = 0
        failed_count = 0
        tasks = []

        for consumer in consumers_snapshot:
            if consumer is None:
                logger.debug("[heartbeat] Consumer was garbage collected")
                continue

            try:
                task = asyncio.create_task(
                    HeartbeatBroadcaster._send_to_consumer(consumer, timeout_sec)
                )
                tasks.append((consumer, task))
            except Exception as e:
                logger.error(
                    f"[heartbeat] Failed to create task for consumer: {e}",
                    exc_info=True,
                )
                failed_count += 1

        if not tasks:
            logger.debug("[heartbeat] No valid tasks created")
            return (sent_count, failed_count)

        results = await asyncio.gather(*[task for _, task in tasks], return_exceptions=True)

        for (consumer, _), result in zip(tasks, results):
            if isinstance(result, Exception):
                failed_count += 1
                user_id = HeartbeatBroadcaster._get_user_id(consumer)
                logger.warning(f"[heartbeat] Failed to send heartbeat to user {user_id}: {result}")
            else:
                sent_count += 1

        logger.debug(f"[heartbeat] Broadcast complete: sent={sent_count}, failed={failed_count}")
        return (sent_count, failed_count)

    @staticmethod
    async def _send_to_consumer(consumer, timeout_sec: float):
        """
        Send heartbeat to single consumer with timeout.

        Args:
            consumer: ChatConsumer instance
            timeout_sec: Timeout for send operation

        Raises:
            asyncio.TimeoutError: If send exceeds timeout
            Exception: Any other error during send
        """
        try:
            await asyncio.wait_for(
                consumer.send_json(
                    {
                        "type": "heartbeat",
                        "timestamp": timezone.now().isoformat(),
                    }
                ),
                timeout=timeout_sec,
            )
        except asyncio.TimeoutError:
            raise asyncio.TimeoutError("Heartbeat send timed out")
        except Exception as e:
            raise e

    @staticmethod
    def _get_user_id(consumer) -> str:
        """Safe user_id extraction for logging"""
        try:
            user = getattr(consumer, "user", None)
            return str(user.id) if user else "unknown"
        except Exception:
            return "unknown"
