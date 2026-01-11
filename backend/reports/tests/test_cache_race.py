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


class TestConcurrentReportGeneration(TestCase):
    """Test concurrent report generation with distributed locks."""

    def setUp(self):
        cache.clear()
        self.generation_count = 0
        self.generation_lock = threading.Lock()
        # Create a test user
        self.user = User.objects.create_user(
            username="testuser", email="test@example.com", password="testpass"
        )

    def tearDown(self):
        cache.clear()
        User.objects.all().delete()

    def _count_generation(self):
        """Track report generation calls."""
        with self.generation_lock:
            self.generation_count += 1

    def _concurrent_requests(self, func, count, *args, **kwargs):
        """Helper to execute function concurrently."""
        results = []
        exceptions = []

        def wrapped_func():
            try:
                result = func(*args, **kwargs)
                results.append(result)
            except Exception as e:
                exceptions.append(e)

        with ThreadPoolExecutor(max_workers=min(count, 20)) as executor:
            futures = [executor.submit(wrapped_func) for _ in range(count)]
            for future in as_completed(futures):
                future.result()

        return results, exceptions

    def test_concurrent_report_generation_single_request(self):
        """Test 20 concurrent requests generate report only once."""

        def generate_report():
            self._count_generation()
            # Simulate generation delay
            time.sleep(0.5)
            return {"data": "test_report"}

        with patch.object(
            ReportGenerationService,
            "_collect_report_data",
            side_effect=generate_report,
        ):
            with patch.object(ReportGenerationService, "_process_report_data", return_value={}):
                with patch.object(
                    ReportGenerationService,
                    "_format_output",
                    return_value={"test": "data"},
                ):
                    service = ReportGenerationService(self.user, "student_progress")
                    filters = {"student_id": 1}

                    results, exceptions = self._concurrent_requests(
                        service.generate, 20, filters=filters
                    )

                    # All requests should succeed
                    self.assertEqual(len(results), 20)
                    self.assertEqual(len(exceptions), 0)

                    # But only 1 actual generation should occur
                    self.assertEqual(self.generation_count, 1)

                    # All responses should have identical data
                    for result in results:
                        self.assertIn("data", result)

    def test_cache_thundering_herd_prevention(self):
        """Test 50 concurrent requests don't cause thundering herd."""
        generation_calls = []
        lock = threading.Lock()

        def track_generation(*args, **kwargs):
            with lock:
                generation_calls.append(time.time())
            time.sleep(0.3)  # Simulate generation time
            return {
                "student_id": 1,
                "progress": 85,
            }

        with patch.object(
            ReportGenerationService,
            "_collect_report_data",
            side_effect=track_generation,
        ):
            with patch.object(ReportGenerationService, "_process_report_data", return_value={}):
                with patch.object(
                    ReportGenerationService,
                    "_format_output",
                    return_value={"progress": 85},
                ):
                    service = ReportGenerationService(self.user, "student_progress")
                    filters = {"student_id": 1}

                    results, exceptions = self._concurrent_requests(
                        service.generate, 50, filters=filters
                    )

                    # All should succeed
                    self.assertEqual(len(results), 50)
                    self.assertEqual(len(exceptions), 0)

                    # Should be only 1 generation (thundering herd prevented)
                    self.assertEqual(len(generation_calls), 1)

    def test_lock_timeout_prevents_deadlock(self):
        """Test lock timeout prevents indefinite waiting."""
        cache_lock = CacheLockService()
        cache_lock.acquire_lock("test_key", timeout=1)

        # Simulate lock without release (crash)
        # Wait thread should timeout
        start = time.time()
        result = cache_lock.wait_for_lock("test_key", max_wait=2, initial_backoff_ms=50)
        elapsed = time.time() - start

        # Should timeout without deadlock
        self.assertFalse(result)
        self.assertGreaterEqual(elapsed, 2)
        self.assertLess(elapsed, 3)  # But not much longer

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

    def test_performance_improvement_vs_baseline(self):
        """Test performance improvement with locks vs without."""
        generation_time = 0.5

        def slow_generate(*args, **kwargs):
            time.sleep(generation_time)
            return {"data": "test"}

        with patch.object(
            ReportGenerationService,
            "_collect_report_data",
            side_effect=slow_generate,
        ):
            with patch.object(ReportGenerationService, "_process_report_data", return_value={}):
                with patch.object(
                    ReportGenerationService,
                    "_format_output",
                    return_value={"test": "data"},
                ):
                    service = ReportGenerationService(self.user, "student_progress")
                    filters = {"student_id": 1}

                    # Measure time for 20 concurrent requests
                    start = time.time()
                    results, exceptions = self._concurrent_requests(
                        service.generate, 20, filters=filters
                    )
                    elapsed = time.time() - start

                    # With locks: should be ~generation_time + coordination overhead
                    # Without locks: would be ~generation_time * 20
                    # Expect 30-50% of sequential time
                    max_sequential_time = generation_time * 5
                    self.assertLess(
                        elapsed,
                        max_sequential_time,
                        f"Concurrent time {elapsed}s should be much less than "
                        f"5x generation time {max_sequential_time}s",
                    )

    def test_cache_stampede_mitigation(self):
        """Test cache stampede is mitigated across multiple report types."""
        reports_generated = []
        lock = threading.Lock()

        def track_report(report_type):
            def generate(*args, **kwargs):
                with lock:
                    reports_generated.append(
                        {
                            "type": report_type,
                            "time": time.time(),
                        }
                    )
                time.sleep(0.2)
                return {"report": report_type}

            return generate

        # Simulate 5 concurrent requests for same report
        with patch.object(
            ReportGenerationService,
            "_collect_report_data",
            side_effect=track_report("student_progress"),
        ):
            with patch.object(ReportGenerationService, "_process_report_data", return_value={}):
                with patch.object(
                    ReportGenerationService,
                    "_format_output",
                    return_value={"data": "test"},
                ):
                    service = ReportGenerationService(self.user, "student_progress")
                    filters = {"class_id": 1}

                    results, exceptions = self._concurrent_requests(
                        service.generate, 5, filters=filters
                    )

                    # Only 1 generation despite 5 requests
                    self.assertEqual(len(reports_generated), 1)

                    # All got results (either from cache or lock)
                    self.assertEqual(len(results), 5)
                    self.assertEqual(len(exceptions), 0)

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
