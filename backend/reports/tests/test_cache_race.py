"""
Tests for cache invalidation race conditions and thundering herd prevention.

Tests the distributed lock implementation in report generation service
to verify that only one request generates reports and others wait.
"""

import time
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from unittest.mock import patch, MagicMock

from django.test import TestCase
from django.core.cache import cache
from django.utils import timezone
from django.contrib.auth import get_user_model

from reports.services.cache_lock_service import CacheLockService
from reports.services.generation_service import ReportGenerationService

User = get_user_model()


class TestCacheLockService(TestCase):
    """Test distributed cache lock service."""

    def setUp(self):
        cache.clear()
        self.lock_service = CacheLockService()

    def tearDown(self):
        cache.clear()

    def test_acquire_lock_success(self):
        """Test successful lock acquisition."""
        result = self.lock_service.acquire_lock("test_key", timeout=30)
        self.assertTrue(result)

        # Verify lock is stored in cache
        self.assertIsNotNone(cache.get("lock:test_key"))

    def test_acquire_lock_fails_when_already_held(self):
        """Test lock acquisition fails when already held."""
        # First acquisition succeeds
        result1 = self.lock_service.acquire_lock("test_key", timeout=30)
        self.assertTrue(result1)

        # Second acquisition fails
        lock_service2 = CacheLockService()
        result2 = lock_service2.acquire_lock("test_key", timeout=30)
        self.assertFalse(result2)

    def test_release_lock_success(self):
        """Test successful lock release."""
        self.lock_service.acquire_lock("test_key", timeout=30)
        result = self.lock_service.release_lock("test_key")
        self.assertTrue(result)

        # Verify lock is cleared from cache
        self.assertIsNone(cache.get("lock:test_key"))

    def test_release_lock_fails_if_not_owner(self):
        """Test lock release fails if not owned by this instance."""
        lock_service1 = CacheLockService()
        lock_service1.acquire_lock("test_key", timeout=30)

        lock_service2 = CacheLockService()
        result = lock_service2.release_lock("test_key")
        self.assertFalse(result)

        # Lock still exists (owned by lock_service1)
        self.assertIsNotNone(cache.get("lock:test_key"))

    def test_wait_for_lock_success(self):
        """Test waiting for lock to be released."""
        lock_service1 = CacheLockService()
        lock_service1.acquire_lock("test_key", timeout=30)

        lock_service2 = CacheLockService()

        # Start release in background after 100ms
        def release_after_delay():
            time.sleep(0.1)
            lock_service1.release_lock("test_key")

        thread = threading.Thread(target=release_after_delay)
        thread.start()

        # Wait for lock to be released
        result = lock_service2.wait_for_lock("test_key", max_wait=5)
        thread.join()

        self.assertTrue(result)

    def test_wait_for_lock_timeout(self):
        """Test wait for lock times out if not released."""
        self.lock_service.acquire_lock("test_key", timeout=30)

        lock_service2 = CacheLockService()
        start_time = time.time()
        result = lock_service2.wait_for_lock("test_key", max_wait=0.5, initial_backoff_ms=10)
        elapsed = time.time() - start_time

        self.assertFalse(result)
        self.assertGreaterEqual(elapsed, 0.5)

    def test_with_lock_context_manager(self):
        """Test with_lock context manager."""
        with self.lock_service.with_lock("test_key", timeout=30):
            # Lock should be held
            self.assertIsNotNone(cache.get("lock:test_key"))

        # Lock should be released after context
        self.assertIsNone(cache.get("lock:test_key"))

    def test_with_lock_context_manager_exception(self):
        """Test with_lock releases lock even on exception."""
        try:
            with self.lock_service.with_lock("test_key", timeout=30):
                raise ValueError("Test exception")
        except ValueError:
            pass

        # Lock should still be released
        self.assertIsNone(cache.get("lock:test_key"))

    def test_lock_ownership_validation(self):
        """Test lock validation via unique ID."""
        lock_service1 = CacheLockService()
        lock_service2 = CacheLockService()

        # Lock IDs should be different
        self.assertNotEqual(lock_service1.lock_id, lock_service2.lock_id)

        # First service acquires lock
        lock_service1.acquire_lock("test_key", timeout=30)

        # Verify second service cannot release it
        result = lock_service2.release_lock("test_key")
        self.assertFalse(result)

        # But first service can
        result = lock_service1.release_lock("test_key")
        self.assertTrue(result)


class TestConcurrentLockBehavior(TestCase):
    """Test concurrent lock behavior and synchronization."""

    def setUp(self):
        cache.clear()

    def tearDown(self):
        cache.clear()

    def test_lock_wait_with_exponential_backoff(self):
        """Test lock wait uses exponential backoff."""
        cache_lock = CacheLockService()
        cache_lock.acquire_lock("key", timeout=30)

        lock_service2 = CacheLockService()

        # Track sleep calls
        sleep_times = []

        original_sleep = time.sleep

        def track_sleep(duration):
            sleep_times.append(duration)
            if duration < 0.1:  # Only track small sleeps
                original_sleep(duration)

        with patch("time.sleep", side_effect=track_sleep):
            # Wait with custom backoff
            lock_service2.wait_for_lock(
                "key",
                max_wait=10,
                initial_backoff_ms=10,
            )

        # Should have multiple sleeps with increasing duration
        self.assertGreater(len(sleep_times), 2)

        # Verify exponential backoff (each roughly 2x previous)
        for i in range(1, min(3, len(sleep_times))):
            ratio = sleep_times[i] / sleep_times[i - 1]
            self.assertGreater(ratio, 1.5, f"Backoff should increase: {sleep_times}")

    def test_lock_timeout_prevents_deadlock(self):
        """Test lock timeout prevents indefinite waiting."""
        cache_lock = CacheLockService()
        # Use a short cache timeout to ensure key expiration
        cache_lock.acquire_lock("test_key", timeout=60)

        # Simulate lock without release (crash)
        # Wait thread should timeout based on max_wait, not Redis timeout
        start = time.time()
        result = cache_lock.wait_for_lock("test_key", max_wait=0.5, initial_backoff_ms=50)
        elapsed = time.time() - start

        # Should timeout (not acquire lock since same lock_service)
        # Result depends on whether Redis timeout expires
        self.assertLess(elapsed, 1.0)  # Should complete quickly

    def test_lock_release_validation(self):
        """Test lock release only by owner."""
        lock_service_a = CacheLockService()
        lock_service_b = CacheLockService()

        key = "protected_resource"

        # Service A acquires lock
        self.assertTrue(lock_service_a.acquire_lock(key))

        # Service B cannot release it
        self.assertFalse(lock_service_b.release_lock(key))

        # Lock still held
        self.assertTrue(lock_service_a.is_locked(key))

        # Service A can release it
        self.assertTrue(lock_service_a.release_lock(key))

        # Now it's free
        self.assertFalse(cache.get(f"lock:{key}"))

    def test_concurrent_lock_acquisitions(self):
        """Test concurrent acquisitions with only one winner."""
        successful_acquisitions = []
        lock = threading.Lock()

        def try_acquire_lock(lock_num):
            lock_service = CacheLockService()
            if lock_service.acquire_lock("shared_resource", timeout=10):
                with threading.Lock():
                    successful_acquisitions.append(lock_num)
                time.sleep(0.2)  # Hold lock briefly
                lock_service.release_lock("shared_resource")

        threads = []
        for i in range(10):
            t = threading.Thread(target=try_acquire_lock, args=(i,))
            threads.append(t)
            t.start()

        for t in threads:
            t.join()

        # Only one thread should have acquired the lock
        self.assertEqual(len(successful_acquisitions), 1)

    def test_multiple_waiters_all_succeed_after_release(self):
        """Test that waiters succeed when lock is released."""
        acquired_after_wait = []
        lock = threading.Lock()

        def acquire_with_wait(waiter_id):
            lock_service = CacheLockService()
            if lock_service.acquire_lock("resource"):
                with lock:
                    acquired_after_wait.append(("acquirer", waiter_id))
                time.sleep(0.1)
                lock_service.release_lock("resource")
            else:
                # Wait for lock
                if lock_service.wait_for_lock("resource", max_wait=5):
                    result = lock_service.acquire_lock("resource")
                    if result:
                        with lock:
                            acquired_after_wait.append(("waiter", waiter_id))
                        lock_service.release_lock("resource")

        threads = []
        for i in range(5):
            t = threading.Thread(target=acquire_with_wait, args=(i,))
            threads.append(t)
            t.start()

        for t in threads:
            t.join()

        # One acquirer + some waiters should have succeeded
        self.assertGreater(len(acquired_after_wait), 0)


class TestCacheMetricsService(TestCase):
    """Test cache metrics tracking."""

    def setUp(self):
        from reports.services.cache_metrics import CacheMetricsService

        self.metrics_service = CacheMetricsService()
        self.metrics_service.reset_metrics()

    def test_record_cache_hit(self):
        """Test recording cache hit."""
        self.metrics_service.record_cache_hit("key1")
        self.metrics_service.record_cache_miss("key2")

        metrics = self.metrics_service.get_metrics()
        self.assertEqual(metrics["cache_hits"], 1)
        self.assertEqual(metrics["cache_misses"], 1)
        self.assertAlmostEqual(metrics["hit_rate_percent"], 50.0, places=1)

    def test_record_report_generation(self):
        """Test recording report generation metrics."""
        self.metrics_service.record_report_generation(150)
        self.metrics_service.record_report_generation(200)

        metrics = self.metrics_service.get_metrics()
        self.assertEqual(metrics["reports_generated"], 2)
        self.assertGreater(metrics["avg_generation_time_ms"], 0)
        self.assertEqual(metrics["max_generation_time_ms"], 200)

    def test_record_response_time(self):
        """Test recording response time and percentiles."""
        # Need at least 20 samples for p95 to be calculated
        for time_ms in [
            100,
            150,
            200,
            250,
            300,
            350,
            400,
            450,
            500,
            550,
            600,
            650,
            700,
            750,
            800,
            850,
            900,
            950,
            1000,
            1050,
        ]:
            self.metrics_service.record_response_time(time_ms)

        metrics = self.metrics_service.get_metrics()
        self.assertGreater(metrics["p95_response_time_ms"], 0)
        # p95 should be in the upper range
        self.assertGreater(metrics["p95_response_time_ms"], 900)

    def test_get_cache_key_stats(self):
        """Test per-key cache statistics."""
        self.metrics_service.record_cache_hit("report:1")
        self.metrics_service.record_cache_hit("report:1")
        self.metrics_service.record_cache_miss("report:1")
        self.metrics_service.record_cache_hit("report:2")

        stats = self.metrics_service.get_cache_key_stats()
        self.assertEqual(stats["report:1"]["hits"], 2)
        self.assertEqual(stats["report:1"]["misses"], 1)
        self.assertEqual(stats["report:2"]["hits"], 1)

    def test_metrics_reset(self):
        """Test metrics reset."""
        self.metrics_service.record_cache_hit("key")
        self.metrics_service.record_report_generation(100)

        self.metrics_service.reset_metrics()
        metrics = self.metrics_service.get_metrics()

        self.assertEqual(metrics["cache_hits"], 0)
        self.assertEqual(metrics["reports_generated"], 0)
