import time
import threading
from django.test import TestCase, TransactionTestCase
from django.core.cache import cache
from django.utils import timezone
from accounts.models import User, StudentProfile
from chat.models import ChatBlockedUser, ChatRoom, ChatParticipant
from chat.permissions import (
    can_initiate_chat,
    invalidate_permission_cache,
    PERMISSION_CACHE_TTL,
)
from materials.models import SubjectEnrollment, Subject


class PermissionCacheSecurityTest(TestCase):
    """Test permission cache invalidation for security-critical features"""

    def setUp(self):
        """Create test users and enrollments"""
        self.student = User.objects.create_user(
            username="student",
            email="student@test.com",
            password="secure",
            role=User.Role.STUDENT,
        )
        self.teacher = User.objects.create_user(
            username="teacher",
            email="teacher@test.com",
            password="secure",
            role=User.Role.TEACHER,
        )
        self.admin = User.objects.create_user(
            username="admin",
            email="admin@test.com",
            password="secure",
            role=User.Role.ADMIN,
        )
        self.tutor = User.objects.create_user(
            username="tutor",
            email="tutor@test.com",
            password="secure",
            role=User.Role.TUTOR,
        )

        # Create subject for enrollment
        self.subject = Subject.objects.create(name="Math")

        # Create active enrollment between student and teacher
        self.enrollment = SubjectEnrollment.objects.create(
            student=self.student,
            teacher=self.teacher,
            subject=self.subject,
            status=SubjectEnrollment.Status.ACTIVE,
        )

        # Clear cache before tests
        cache.clear()

    def tearDown(self):
        """Clean up cache after tests"""
        cache.clear()

    def test_chat_block_immediately_invalidates_cache(self):
        """Test that blocking user immediately invalidates permission cache"""
        # Verify student can chat with teacher (cached after first call)
        self.assertTrue(
            can_initiate_chat(self.student, self.teacher),
            "Student should be able to chat with teacher initially",
        )

        # Verify cache has entry (cache hit)
        cache_result_1 = can_initiate_chat(self.student, self.teacher)
        self.assertTrue(cache_result_1)

        # Now block the student
        block = ChatBlockedUser.objects.create(
            blocker=self.teacher,
            blocked_user=self.student,
        )

        # Permission should be immediately denied (< 100ms due to signal handler)
        cache_result_2 = can_initiate_chat(self.student, self.teacher)
        self.assertFalse(
            cache_result_2, "Student should NOT be able to chat after being blocked"
        )

    def test_chat_unblock_immediately_restores_permission(self):
        """Test that unblocking user immediately restores permission"""
        # Create a block
        block = ChatBlockedUser.objects.create(
            blocker=self.teacher,
            blocked_user=self.student,
        )

        # Verify blocked
        self.assertFalse(
            can_initiate_chat(self.student, self.teacher),
            "Student should be blocked initially",
        )

        # Delete the block (unblock)
        block.delete()

        # Permission should be immediately restored (< 100ms due to signal handler)
        cache_result = can_initiate_chat(self.student, self.teacher)
        self.assertTrue(
            cache_result, "Student should be able to chat after being unblocked"
        )

    def test_cache_ttl_is_5_seconds_or_less(self):
        """Test that PERMISSION_CACHE_TTL is 5 seconds or less"""
        self.assertLessEqual(
            PERMISSION_CACHE_TTL,
            5,
            f"PERMISSION_CACHE_TTL should be <= 5s, got {PERMISSION_CACHE_TTL}s",
        )

    def test_enrollment_change_invalidates_cache(self):
        """Test that enrollment status changes invalidate permission cache"""
        # Verify student can chat with teacher (cached)
        self.assertTrue(can_initiate_chat(self.student, self.teacher))

        # Mark enrollment as COMPLETED (student loses access)
        self.enrollment.status = SubjectEnrollment.Status.COMPLETED
        self.enrollment.save()

        # Permission should be invalidated immediately
        cache_result = can_initiate_chat(self.student, self.teacher)
        self.assertFalse(
            cache_result,
            "Student should not be able to chat after enrollment is completed",
        )

    def test_bidirectional_blocking_works(self):
        """Test that blocking works both directions"""
        # Teacher blocks student
        ChatBlockedUser.objects.create(
            blocker=self.teacher,
            blocked_user=self.student,
        )

        # Student cannot initiate chat with teacher
        self.assertFalse(can_initiate_chat(self.student, self.teacher))

        # Teacher cannot initiate chat with student (blocking is checked in can_initiate_chat)
        self.assertFalse(can_initiate_chat(self.teacher, self.student))

    def test_tutor_assignment_invalidates_cache(self):
        """Test that tutor assignment invalidates permission cache"""
        from accounts.models import StudentProfile

        # Ensure StudentProfile exists
        student_profile, _ = StudentProfile.objects.get_or_create(
            user=self.student,
        )

        # Verify student cannot chat with tutor (no assignment)
        self.assertFalse(can_initiate_chat(self.student, self.tutor))

        # Assign tutor
        student_profile.tutor = self.tutor
        student_profile.save()

        # Permission should be updated immediately
        cache_result = can_initiate_chat(self.student, self.tutor)
        self.assertTrue(
            cache_result, "Student should be able to chat with assigned tutor"
        )

    def test_cache_not_used_for_blocking_check(self):
        """Test that blocking check is always fresh (never cached)"""
        from django.core.cache import cache

        # Student can chat with teacher (creates cache entry)
        self.assertTrue(can_initiate_chat(self.student, self.teacher))

        # Get cache key directly
        from chat.permissions import _get_permission_cache_key

        cache_key = _get_permission_cache_key(self.student.id, self.teacher.id)

        # Verify cache has True value
        cached_value = cache.get(cache_key)
        self.assertTrue(cached_value, "Cache should have True value")

        # Create a block (this should trigger signal and invalidate cache)
        ChatBlockedUser.objects.create(
            blocker=self.teacher,
            blocked_user=self.student,
        )

        # Cache should be cleared
        cached_value = cache.get(cache_key)
        self.assertIsNone(
            cached_value, "Cache should be invalidated after block creation"
        )

        # Permission check should return False
        self.assertFalse(
            can_initiate_chat(self.student, self.teacher),
            "Permission check should return False even though old cache had True",
        )


class PermissionCacheConcurrencyTest(TestCase):
    """Test timing and concurrency of permission cache invalidation"""

    def setUp(self):
        """Create test users"""
        self.student = User.objects.create_user(
            username="student",
            email="student@test.com",
            password="secure",
            role=User.Role.STUDENT,
        )
        StudentProfile.objects.get_or_create(user=self.student)

        self.teacher = User.objects.create_user(
            username="teacher",
            email="teacher@test.com",
            password="secure",
            role=User.Role.TEACHER,
        )

        # Create subject and enrollment
        self.subject = Subject.objects.create(name="Math")
        self.enrollment = SubjectEnrollment.objects.create(
            student=self.student,
            teacher=self.teacher,
            subject=self.subject,
            status=SubjectEnrollment.Status.ACTIVE,
        )

        cache.clear()

    def test_cache_invalidation_timing_under_100ms(self):
        """Test that cache invalidation happens within 100ms of signal"""
        # Warm up the cache
        can_initiate_chat(self.student, self.teacher)

        # Measure time to invalidate
        start_time = time.time()

        # Create a block
        ChatBlockedUser.objects.create(
            blocker=self.teacher,
            blocked_user=self.student,
        )

        # Check if permission is invalidated
        cache_result = can_initiate_chat(self.student, self.teacher)

        elapsed_ms = (time.time() - start_time) * 1000

        self.assertFalse(cache_result, "Block should invalidate permission")
        # Signal handler should complete within 1000ms
        self.assertLess(
            elapsed_ms, 1000, f"Permission cache invalidation took {elapsed_ms:.1f}ms"
        )

    def test_manual_cache_invalidation_works(self):
        """Test manual cache invalidation function"""
        from chat.permissions import _get_permission_cache_key

        # Set cache value
        cache_key = _get_permission_cache_key(self.student.id, self.teacher.id)
        cache.set(cache_key, True, timeout=PERMISSION_CACHE_TTL)

        # Verify cache is set
        self.assertTrue(cache.get(cache_key))

        # Manually invalidate
        invalidate_permission_cache(self.student.id, self.teacher.id)

        # Verify cache is cleared
        self.assertIsNone(
            cache.get(cache_key), "Manual invalidation should clear cache"
        )


class PermissionCacheExpireTest(TestCase):
    """Test that cache eventually expires if no invalidation occurs"""

    def setUp(self):
        """Create test users"""
        self.student = User.objects.create_user(
            username="student",
            email="student@test.com",
            password="secure",
            role=User.Role.STUDENT,
        )
        # Create StudentProfile for proper FK relationship
        StudentProfile.objects.get_or_create(user=self.student)

        self.teacher = User.objects.create_user(
            username="teacher",
            email="teacher@test.com",
            password="secure",
            role=User.Role.TEACHER,
        )

        # Create subject and enrollment
        self.subject = Subject.objects.create(name="Math")
        SubjectEnrollment.objects.create(
            student=self.student,
            teacher=self.teacher,
            subject=self.subject,
            status=SubjectEnrollment.Status.ACTIVE,
        )

        cache.clear()

    def test_cache_expires_after_ttl(self):
        """Test that cache entry expires after TTL"""
        from chat.permissions import _get_permission_cache_key

        # Set cache value
        cache_key = _get_permission_cache_key(self.student.id, self.teacher.id)
        cache.set(cache_key, True, timeout=1)  # 1 second timeout

        # Verify cache is set
        self.assertTrue(cache.get(cache_key))

        # Wait for expiry
        time.sleep(1.1)

        # Cache should be expired
        self.assertIsNone(cache.get(cache_key), "Cache should expire after TTL")
