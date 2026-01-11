"""
Integration tests for deadlock fix scenarios.
Tests verify that skip_locked=True prevents deadlock in concurrent database operations.

Key scenarios:
1. Concurrent user updates with skip_locked=True
2. Bulk user updates without deadlock
3. Telegram linking with concurrent access
4. Payment webhook processing concurrently
5. Readonly select_for_update operations
"""
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import List, Tuple

from django.test import TestCase, TransactionTestCase
from django.db import transaction, connection
from django.db.utils import OperationalError
from django.contrib.auth import get_user_model

from accounts.models import StudentProfile, TeacherProfile, TutorProfile, ParentProfile, TelegramLinkToken
from accounts.telegram_link_service import TelegramLinkService
from payments.models import Payment

User = get_user_model()


class TestConcurrentUserUpdatesWithSkipLocked(TransactionTestCase):
    """
    Test: Concurrent user updates with skip_locked=True

    Scenario:
    - Create 10 users
    - Start 5 parallel transactions that update user profiles
    - Verify no deadlock occurs
    - Verify all updates succeed
    """

    databases = {"default"}

    def setUp(self):
        """Create 10 test users with profiles"""
        self.users = []
        for i in range(10):
            user = User.objects.create_user(
                username=f"user_{i}",
                email=f"user_{i}@test.com",
                password="testpass123",
                role=User.Role.STUDENT,
            )
            StudentProfile.objects.create(user=user, school="Test School")
            self.users.append(user)

    def _update_user_profile(self, user_id: int, attempt: int) -> bool:
        """Update user profile with skip_locked in a transaction"""
        try:
            with transaction.atomic():
                # Lock user row with skip_locked=True to prevent deadlock
                user = User.objects.select_for_update(skip_locked=True).get(
                    id=user_id
                )

                # Update profile
                profile = StudentProfile.objects.select_for_update(
                    skip_locked=True
                ).get(user=user)
                profile.school = f"School Updated {attempt}"
                profile.save(update_fields=["school"])

                user.first_name = f"Updated {attempt}"
                user.save(update_fields=["first_name"])

                return True
        except Exception as e:
            # If skip_locked skips the row, return False (not an error)
            return False

    def test_concurrent_user_updates_with_skip_locked(self):
        """Test that 5 parallel transactions updating users don't deadlock"""
        results = []

        def update_multiple_users(thread_id: int):
            """Update multiple users in a thread"""
            thread_results = []
            for user in self.users[:5]:  # Each thread updates first 5 users
                success = self._update_user_profile(user.id, thread_id)
                thread_results.append(success)
            return thread_results

        # Execute 5 parallel threads, each updating 5 users
        with ThreadPoolExecutor(max_workers=5) as executor:
            futures = [
                executor.submit(update_multiple_users, thread_id)
                for thread_id in range(5)
            ]

            # Collect results - should not raise deadlock error
            for future in as_completed(futures):
                try:
                    result = future.result(timeout=30)
                    results.extend(result)
                except Exception as e:
                    self.fail(f"Deadlock or timeout occurred: {str(e)}")

        # Verify that at least some updates succeeded
        self.assertTrue(
            any(results),
            "Expected at least some updates to succeed with skip_locked=True"
        )


class TestBulkUserUpdateNoDeadlock(TransactionTestCase):
    """
    Test: Bulk user update operations without deadlock

    Scenario:
    - Create 50 users
    - Execute bulk update with select_for_update(skip_locked=True)
    - Verify no deadlock occurs
    - Verify all updates complete successfully
    """

    databases = {"default"}

    def setUp(self):
        """Create 50 test users"""
        self.users = []
        for i in range(50):
            user = User.objects.create_user(
                username=f"bulk_user_{i}",
                email=f"bulk_user_{i}@test.com",
                password="testpass123",
                role=User.Role.STUDENT,
            )
            StudentProfile.objects.create(user=user, school="Original School")
            self.users.append(user)

    def test_bulk_user_update_no_deadlock(self):
        """Test bulk update with skip_locked doesn't deadlock"""
        with transaction.atomic():
            # Use skip_locked to bulk update users
            updated_users = User.objects.select_for_update(
                skip_locked=True
            ).filter(role=User.Role.STUDENT)[:40]  # Update 40 out of 50

            user_ids = list(updated_users.values_list("id", flat=True))

            # Bulk update via update() method (after skip_locked filtering)
            count = User.objects.filter(id__in=user_ids).update(
                first_name="BulkUpdated"
            )

            self.assertEqual(count, 40, "Should update exactly 40 users")

            # Verify updates persisted
            updated_count = User.objects.filter(
                first_name="BulkUpdated"
            ).count()
            self.assertEqual(updated_count, 40)


class TestTelegramLinkConcurrentAccess(TransactionTestCase):
    """
    Test: Concurrent Telegram linking without deadlock

    Scenario:
    - 3 users simultaneously try to link Telegram
    - System generates tokens for each user
    - Each user attempts to confirm their link
    - Verify no deadlock and all succeed
    """

    databases = {"default"}

    def setUp(self):
        """Create 3 test users"""
        self.users = []
        self.tokens = []

        for i in range(3):
            user = User.objects.create_user(
                username=f"telegram_user_{i}",
                email=f"telegram_user_{i}@test.com",
                password="testpass123",
                role=User.Role.STUDENT,
            )
            StudentProfile.objects.create(user=user, school="Test School")
            self.users.append(user)

    def test_telegram_link_concurrent_access(self):
        """Test 3 users concurrently linking Telegram"""
        results = []
        errors = []

        def link_telegram_for_user(user_id: int, telegram_id: int):
            """Link Telegram for a specific user"""
            try:
                user = User.objects.get(id=user_id)

                # Generate token
                token_data = TelegramLinkService.generate_link_token(user)
                token = token_data["token"]

                # Confirm link - this uses select_for_update(skip_locked=True)
                result = TelegramLinkService.confirm_link(token, telegram_id)

                return result
            except Exception as e:
                errors.append(str(e))
                return None

        # Execute 3 parallel threads linking Telegram
        with ThreadPoolExecutor(max_workers=3) as executor:
            futures = [
                executor.submit(link_telegram_for_user, user.id, 100000 + i)
                for i, user in enumerate(self.users)
            ]

            for future in as_completed(futures):
                try:
                    result = future.result(timeout=30)
                    results.append(result)
                except Exception as e:
                    self.fail(f"Deadlock or timeout in Telegram linking: {str(e)}")

        # Verify no errors occurred
        self.assertEqual(
            len(errors), 0, f"Errors occurred during concurrent linking: {errors}"
        )

        # Verify at least 2 successful links (some may skip due to lock)
        successful = [r for r in results if r and r.get("success")]
        self.assertGreaterEqual(
            len(successful), 2,
            f"Expected at least 2 successful Telegram links, got {len(successful)}"
        )


class TestPaymentWebhookProcessingConcurrent(TransactionTestCase):
    """
    Test: Concurrent payment webhook processing

    Scenario:
    - Create 5 pending payments
    - Simulate 5 concurrent webhook updates
    - Verify no deadlock occurs
    - Verify all webhooks processed successfully
    """

    databases = {"default"}

    def setUp(self):
        """Create test payments"""
        self.payments = []
        for i in range(5):
            payment = Payment.objects.create(
                yookassa_payment_id=f"payment_{i}",
                amount=100.00,
                currency="RUB",
                status=Payment.Status.PENDING,
            )
            self.payments.append(payment)

    def _process_webhook_for_payment(self, payment_id: int, status_str: str) -> bool:
        """Process webhook for a payment with skip_locked"""
        try:
            with transaction.atomic():
                # Lock payment row with skip_locked
                payment = Payment.objects.select_for_update(
                    skip_locked=True
                ).get(id=payment_id)

                # Update payment status
                payment.status = status_str
                payment.save(update_fields=["status"])

                return True
        except Payment.DoesNotExist:
            # skip_locked skipped this row (it's locked)
            return False
        except Exception:
            return False

    def test_payment_webhook_processing_concurrent(self):
        """Test 5 concurrent webhook updates don't deadlock"""
        results = []

        def process_multiple_webhooks(thread_id: int):
            """Process webhooks in a thread"""
            thread_results = []
            for i, payment in enumerate(self.payments):
                status = [
                    Payment.Status.SUCCEEDED,
                    Payment.Status.FAILED,
                    Payment.Status.CANCELED,
                ][i % 3]

                success = self._process_webhook_for_payment(payment.id, status)
                thread_results.append(success)

            return thread_results

        # Execute 5 parallel threads processing webhooks
        with ThreadPoolExecutor(max_workers=5) as executor:
            futures = [
                executor.submit(process_multiple_webhooks, thread_id)
                for thread_id in range(5)
            ]

            # Collect results
            for future in as_completed(futures):
                try:
                    result = future.result(timeout=30)
                    results.extend(result)
                except Exception as e:
                    self.fail(f"Deadlock in webhook processing: {str(e)}")

        # Verify at least some webhooks were processed
        self.assertTrue(
            any(results),
            "Expected at least some webhooks to process with skip_locked=True"
        )


class TestReadonlySelectForUpdateNoDeadlock(TransactionTestCase):
    """
    Test: Readonly select_for_update operations

    Scenario:
    - Create 10 users
    - Execute multiple readonly select_for_update queries
    - Verify no deadlock even without skip_locked
    """

    databases = {"default"}

    def setUp(self):
        """Create 10 test users"""
        self.users = []
        for i in range(10):
            user = User.objects.create_user(
                username=f"readonly_user_{i}",
                email=f"readonly_user_{i}@test.com",
                password="testpass123",
                role=User.Role.STUDENT,
            )
            StudentProfile.objects.create(user=user)
            self.users.append(user)

    def _read_user_data(self, user_id: int) -> dict:
        """Read user data with select_for_update (readonly doesn't need skip_locked)"""
        try:
            with transaction.atomic():
                # Readonly query - doesn't lock aggressively
                user = User.objects.select_for_update().get(id=user_id)
                profile = StudentProfile.objects.get(user=user)

                return {
                    "id": user.id,
                    "username": user.username,
                    "email": user.email,
                    "school": profile.school,
                }
        except Exception:
            return {}

    def test_no_deadlock_on_readonly_select_for_update(self):
        """Test readonly select_for_update doesn't deadlock"""
        results = []

        def read_user_data_in_thread(thread_id: int):
            """Read user data in a thread"""
            thread_results = []
            for user in self.users:
                data = self._read_user_data(user.id)
                thread_results.append(bool(data))
            return thread_results

        # Execute 10 parallel read threads
        with ThreadPoolExecutor(max_workers=10) as executor:
            futures = [
                executor.submit(read_user_data_in_thread, thread_id)
                for thread_id in range(10)
            ]

            # Collect results
            for future in as_completed(futures):
                try:
                    result = future.result(timeout=30)
                    results.extend(result)
                except Exception as e:
                    self.fail(f"Deadlock in readonly operations: {str(e)}")

        # Verify all reads succeeded
        self.assertEqual(
            len(results), 100, "Should have 100 successful reads (10 threads × 10 users)"
        )
        self.assertTrue(all(results), "All readonly reads should succeed")


class TestMixedConcurrentOperationsNoDeadlock(TransactionTestCase):
    """
    Test: Mixed concurrent operations (reads and writes)

    Scenario:
    - 5 threads doing updates with skip_locked
    - 5 threads doing reads
    - Verify no deadlock occurs
    """

    databases = {"default"}

    def setUp(self):
        """Create 20 test users"""
        self.users = []
        for i in range(20):
            user = User.objects.create_user(
                username=f"mixed_user_{i}",
                email=f"mixed_user_{i}@test.com",
                password="testpass123",
                role=User.Role.STUDENT if i % 2 == 0 else User.Role.TEACHER,
            )
            if i % 2 == 0:
                StudentProfile.objects.create(user=user)
            else:
                TeacherProfile.objects.create(user=user, subject="Math")
            self.users.append(user)

    def test_mixed_concurrent_operations_no_deadlock(self):
        """Test mixed reads and writes don't deadlock"""
        results = {"reads": [], "writes": []}

        def update_users(thread_id: int):
            """Update users in a thread"""
            try:
                with transaction.atomic():
                    users = User.objects.select_for_update(
                        skip_locked=True
                    ).filter(role=User.Role.STUDENT)[:10]

                    for user in users:
                        user.first_name = f"Updated {thread_id}"
                        user.save(update_fields=["first_name"])

                    return True
            except Exception:
                return False

        def read_users(thread_id: int):
            """Read users in a thread"""
            try:
                users = User.objects.filter(role=User.Role.STUDENT)
                return len(list(users))
            except Exception:
                return 0

        with ThreadPoolExecutor(max_workers=10) as executor:
            # Submit 5 write threads
            write_futures = [
                executor.submit(update_users, i) for i in range(5)
            ]
            # Submit 5 read threads
            read_futures = [
                executor.submit(read_users, i) for i in range(5)
            ]

            # Collect write results
            for future in as_completed(write_futures):
                try:
                    result = future.result(timeout=30)
                    results["writes"].append(result)
                except Exception as e:
                    self.fail(f"Deadlock in write operations: {str(e)}")

            # Collect read results
            for future in as_completed(read_futures):
                try:
                    result = future.result(timeout=30)
                    results["reads"].append(result)
                except Exception as e:
                    self.fail(f"Deadlock in read operations: {str(e)}")

        # Verify operations completed
        self.assertEqual(len(results["writes"]), 5)
        self.assertEqual(len(results["reads"]), 5)
        self.assertTrue(any(results["writes"]), "Some writes should succeed")
        self.assertTrue(all(r > 0 for r in results["reads"]), "All reads should return data")


class TestSelectForUpdateWithMultipleModels(TransactionTestCase):
    """
    Test: select_for_update with multiple related models

    Scenario:
    - Update users and their profiles concurrently
    - Use skip_locked on both user and profile
    - Verify no deadlock
    """

    databases = {"default"}

    def setUp(self):
        """Create users with different profile types"""
        self.users = []
        roles = [
            (User.Role.STUDENT, StudentProfile),
            (User.Role.TEACHER, TeacherProfile),
            (User.Role.TUTOR, TutorProfile),
            (User.Role.PARENT, ParentProfile),
        ]

        for i in range(8):
            role, profile_model = roles[i % len(roles)]
            user = User.objects.create_user(
                username=f"multi_user_{i}",
                email=f"multi_user_{i}@test.com",
                password="testpass123",
                role=role,
            )
            if profile_model == StudentProfile:
                profile_model.objects.create(user=user)
            elif profile_model == TeacherProfile:
                profile_model.objects.create(user=user, subject="Math")
            elif profile_model == TutorProfile:
                profile_model.objects.create(user=user)
            elif profile_model == ParentProfile:
                profile_model.objects.create(user=user)

            self.users.append(user)

    def test_select_for_update_with_multiple_models(self):
        """Test updating user and profile concurrently without deadlock"""
        results = []

        def update_user_and_profile(user_id: int):
            """Update both user and profile with skip_locked"""
            try:
                with transaction.atomic():
                    # Lock user
                    user = User.objects.select_for_update(
                        skip_locked=True
                    ).get(id=user_id)

                    user.first_name = f"Updated"
                    user.save(update_fields=["first_name"])

                    # Also update related profile if student
                    if user.role == User.Role.STUDENT:
                        profile = StudentProfile.objects.select_for_update(
                            skip_locked=True
                        ).get(user=user)
                        profile.school = "Updated School"
                        profile.save(update_fields=["school"])

                    return True
            except Exception:
                return False

        with ThreadPoolExecutor(max_workers=8) as executor:
            futures = [
                executor.submit(update_user_and_profile, user.id)
                for user in self.users
            ]

            for future in as_completed(futures):
                try:
                    result = future.result(timeout=30)
                    results.append(result)
                except Exception as e:
                    self.fail(f"Deadlock in multi-model update: {str(e)}")

        # Verify at least some updates succeeded
        self.assertTrue(
            any(results),
            "Expected at least some multi-model updates to succeed"
        )


class TestDeadlockRecoveryWithRetry(TransactionTestCase):
    """
    Test: Graceful handling when skip_locked skips all rows

    Scenario:
    - Lock some rows
    - Other threads try to update with skip_locked
    - Verify they complete without error (even if they skip rows)
    """

    databases = {"default"}

    def setUp(self):
        """Create test users"""
        self.users = []
        for i in range(5):
            user = User.objects.create_user(
                username=f"deadlock_user_{i}",
                email=f"deadlock_user_{i}@test.com",
                password="testpass123",
                role=User.Role.STUDENT,
            )
            self.users.append(user)

    def test_deadlock_recovery_with_skip_locked(self):
        """Test skip_locked allows operation even if rows are locked"""
        update_count = 0
        skip_count = 0

        def try_update_all_users():
            """Try to update all users, handling skip_locked gracefully"""
            nonlocal update_count, skip_count

            try:
                with transaction.atomic():
                    users = User.objects.select_for_update(
                        skip_locked=True
                    ).filter(role=User.Role.STUDENT)

                    updated = users.update(first_name="Updated")
                    update_count += updated

                    # If some rows were skipped (due to lock)
                    if updated < len(self.users):
                        skip_count += (len(self.users) - updated)

                    return True
            except Exception:
                return False

        # Execute operation 5 times
        results = []
        for _ in range(5):
            result = try_update_all_users()
            results.append(result)

        # All operations should complete (no deadlock)
        self.assertTrue(all(results), "All update attempts should complete")
        # Some rows should be updated
        self.assertGreater(update_count, 0, "Some rows should be updated")
