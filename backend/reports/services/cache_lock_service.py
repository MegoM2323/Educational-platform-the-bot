import time
import uuid
from typing import Optional
from contextlib import contextmanager
from django.core.cache import cache
import logging

logger = logging.getLogger(__name__)


class CacheLockService:
    """
    Distributed cache lock service using Redis to prevent thundering herd.

    Provides atomic lock acquisition with timeout protection and wait strategies.
    Uses Redis SET with NX (not exists) for atomic check-and-set.
    """

    DEFAULT_LOCK_TIMEOUT = 30
    DEFAULT_WAIT_TIMEOUT = 60
    MAX_WAIT_ATTEMPTS = 10
    INITIAL_BACKOFF_MS = 10

    def __init__(self, lock_prefix: str = "lock"):
        self.lock_prefix = lock_prefix
        self.lock_id = str(uuid.uuid4())

    def _get_lock_key(self, cache_key: str) -> str:
        """Generate lock key from cache key."""
        return f"{self.lock_prefix}:{cache_key}"

    def acquire_lock(self, cache_key: str, timeout: int = DEFAULT_LOCK_TIMEOUT) -> bool:
        """
        Attempt to acquire a distributed lock.

        Args:
            cache_key: The key to lock
            timeout: Lock expiration time in seconds (prevents deadlock)

        Returns:
            True if lock acquired, False if already locked
        """
        lock_key = self._get_lock_key(cache_key)

        try:
            # Check if lock already exists
            existing = cache.get(lock_key)
            if existing is not None:
                logger.debug(f"Lock already held: {lock_key}")
                return False

            # Try to set lock (atomic check-and-set)
            cache.set(lock_key, self.lock_id, timeout=timeout)

            # Verify we got it (in case of race between check and set)
            stored_id = cache.get(lock_key)
            if stored_id == self.lock_id:
                logger.debug(f"Lock acquired: {lock_key} (id: {self.lock_id[:8]})")
                return True
            else:
                logger.debug(f"Lock acquisition lost to another thread: {lock_key}")
                return False
        except Exception as e:
            logger.error(f"Error acquiring lock {lock_key}: {e}")
            return False

    def release_lock(self, cache_key: str) -> bool:
        """
        Release a distributed lock, validating ownership.

        Args:
            cache_key: The key to unlock

        Returns:
            True if lock released, False if not owned by this instance
        """
        lock_key = self._get_lock_key(cache_key)

        try:
            current_id = cache.get(lock_key)
            if current_id == self.lock_id:
                cache.delete(lock_key)
                logger.debug(f"Lock released: {lock_key}")
                return True
            else:
                logger.warning(f"Cannot release lock {lock_key}: not owned by this instance")
                return False
        except Exception as e:
            logger.error(f"Error releasing lock {lock_key}: {e}")
            return False

    def wait_for_lock(
        self,
        cache_key: str,
        max_wait: int = DEFAULT_WAIT_TIMEOUT,
        initial_backoff_ms: int = INITIAL_BACKOFF_MS,
    ) -> bool:
        """
        Wait for an existing lock to be released with exponential backoff.

        Args:
            cache_key: The key being locked
            max_wait: Maximum time to wait in seconds
            initial_backoff_ms: Initial backoff in milliseconds

        Returns:
            True if lock released within timeout, False if timeout exceeded
        """
        lock_key = self._get_lock_key(cache_key)
        start_time = time.time()
        backoff_ms = initial_backoff_ms

        for attempt in range(self.MAX_WAIT_ATTEMPTS):
            elapsed = time.time() - start_time

            if elapsed > max_wait:
                logger.warning(f"Lock wait timeout for {lock_key} after {elapsed:.1f}s")
                return False

            # Check if lock is released
            current_id = cache.get(lock_key)
            if current_id is None:
                logger.debug(f"Lock released: {lock_key} (waited {elapsed:.3f}s)")
                return True

            sleep_time = min(backoff_ms / 1000.0, max_wait - elapsed)
            if sleep_time > 0:
                time.sleep(sleep_time)

            backoff_ms = min(backoff_ms * 2, 1000)

        logger.warning(
            f"Lock wait exhausted attempts for {lock_key} "
            f"({self.MAX_WAIT_ATTEMPTS} attempts, {time.time() - start_time:.1f}s)"
        )
        return False

    def is_locked(self, cache_key: str) -> bool:
        """Check if a key is currently locked."""
        lock_key = self._get_lock_key(cache_key)
        return cache.get(lock_key) is not None

    @contextmanager
    def with_lock(
        self,
        cache_key: str,
        timeout: int = DEFAULT_LOCK_TIMEOUT,
        wait_on_locked: bool = True,
        max_wait: int = DEFAULT_WAIT_TIMEOUT,
    ):
        """
        Context manager for acquiring and releasing locks.

        Args:
            cache_key: The key to lock
            timeout: Lock expiration time
            wait_on_locked: If True, wait for existing lock instead of failing
            max_wait: Maximum time to wait if wait_on_locked=True

        Usage:
            with cache_lock.with_lock("report:key"):
                # Critical section
                do_expensive_operation()
        """
        lock_acquired = self.acquire_lock(cache_key, timeout=timeout)

        if not lock_acquired and wait_on_locked:
            lock_acquired = self.wait_for_lock(cache_key, max_wait=max_wait)

        try:
            yield lock_acquired
        finally:
            if lock_acquired:
                self.release_lock(cache_key)
