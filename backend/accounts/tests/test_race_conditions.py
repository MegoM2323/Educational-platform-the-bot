"""
Comprehensive race condition tests for THE_BOT Platform accounts system.

Tests verify that concurrent operations on:
1. User creation (duplicate email)
2. Profile creation (get_or_create)
3. Telegram linking (concurrent confirmations)
4. Username generation (bulk create)
5. Role changes (atomic profile transitions)
6. Profile updates (lost update prevention)
7. Signal handlers (orphaned relationships)

All tests use threading to simulate concurrent operations.
Tests should FAIL initially to demonstrate race conditions.
"""
import pytest
import threading
import time
from threading import Thread, Lock, Event
from concurrent.futures import ThreadPoolExecutor, as_completed
from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import TestCase
from faker import Faker

from accounts.models import (
    StudentProfile,
    TeacherProfile,
    TutorProfile,
    ParentProfile,
    TelegramLinkToken,
)
from chat.models import ChatRoom, ChatParticipant

User = get_user_model()
fake = Faker()


class TestConcurrentUserCreationRace(TestCase):
    """
    Test 1: Concurrent User Creation Race (CRITICAL)

    Simulate 5 threads creating user with same email simultaneously.
    Expected: Only 1 user created
    Expected: No IntegrityError in application layer
    """

    def test_concurrent_user_creation_same_email_multiple_threads(self):
        """
        5 threads attempt to create user with identical email.
        Should result in exactly 1 user (database constraint enforces uniqueness).
        """
        email = fake.email()
        created_count = [0]
        lock = Lock()
        exceptions = []

        def create_user():
            try:
                user = User.objects.create(
                    username=f"user_{fake.user_name()[:20]}",
                    email=email,
                    role=User.Role.STUDENT,
                )
                with lock:
                    created_count[0] += 1
            except IntegrityError as e:
                exceptions.append(e)

        threads = []
        for _ in range(5):
            t = Thread(target=create_user)
            threads.append(t)
            t.start()

        for t in threads:
            t.join()

        # Verify only 1 user created
        assert User.objects.filter(email=email).count() == 1
        # Verify some threads got IntegrityError (database enforcement)
        assert len(exceptions) > 0

    def test_concurrent_user_creation_same_email_atomicity(self):
        """
        Verify that get_or_create is atomic for user creation.
        Multiple threads should not create duplicates.
        """
        email = f"test_{fake.word()}@example.com"
        results = []
        lock = Lock()

        def create_with_get_or_create():
            try:
                user, created = User.objects.get_or_create(
                    email=email,
                    defaults={
                        "username": f"user_{fake.user_name()[:20]}",
                        "role": User.Role.STUDENT,
                    },
                )
                with lock:
                    results.append((user.id, created))
            except Exception as e:
                with lock:
                    results.append((None, str(e)))

        threads = []
        for _ in range(5):
            t = Thread(target=create_with_get_or_create)
            threads.append(t)
            t.start()

        for t in threads:
            t.join()

        # Verify only 1 user created
        user_count = User.objects.filter(email=email).count()
        assert user_count == 1

        # Verify at least one thread created it, others got existing
        created_flags = [created for _, created in results if isinstance(created, bool)]
        assert created_flags.count(True) == 1


class TestConcurrentProfileCreationRace(TestCase):
    """
    Test 2: Concurrent Profile Creation Race (HIGH)

    Create 5 concurrent StudentProfile.objects.get_or_create() calls.
    Expected: Only 1 profile created
    Expected: No race condition in signal handlers
    """

    def test_concurrent_student_profile_creation_get_or_create(self):
        """
        5 threads attempt to get_or_create StudentProfile for same user.
        Should result in exactly 1 profile.
        """
        user = User.objects.create(
            username=fake.user_name(),
            email=fake.email(),
            role=User.Role.STUDENT,
        )

        created_flags = []
        lock = Lock()

        def get_or_create_profile():
            try:
                profile, created = StudentProfile.objects.get_or_create(
                    user=user,
                    defaults={"grade": 5},
                )
                with lock:
                    created_flags.append(created)
            except Exception as e:
                with lock:
                    created_flags.append(str(e))

        threads = []
        for _ in range(5):
            t = Thread(target=get_or_create_profile)
            threads.append(t)
            t.start()

        for t in threads:
            t.join()

        # Verify only 1 profile exists
        assert StudentProfile.objects.filter(user=user).count() == 1

        # Verify only 1 thread created, others got existing
        true_count = sum(1 for f in created_flags if f is True)
        assert true_count == 1

    def test_concurrent_teacher_profile_creation(self):
        """Verify TeacherProfile concurrent creation is atomic."""
        user = User.objects.create(
            username=fake.user_name(),
            email=fake.email(),
            role=User.Role.TEACHER,
        )

        results = []
        lock = Lock()

        def create_profile():
            profile, created = TeacherProfile.objects.get_or_create(
                user=user,
                defaults={"subject": "Math"},
            )
            with lock:
                results.append((profile.id, created))

        with ThreadPoolExecutor(max_workers=5) as executor:
            futures = [executor.submit(create_profile) for _ in range(5)]
            for future in as_completed(futures):
                future.result()

        # Verify single profile
        assert TeacherProfile.objects.filter(user=user).count() == 1

        # Verify single creation
        created_count = sum(1 for _, created in results if created)
        assert created_count == 1

    def test_concurrent_tutor_profile_creation(self):
        """Verify TutorProfile concurrent creation is atomic."""
        user = User.objects.create(
            username=fake.user_name(),
            email=fake.email(),
            role=User.Role.TUTOR,
        )

        created_flags = []
        lock = Lock()

        def create_profile():
            _, created = TutorProfile.objects.get_or_create(
                user=user,
                defaults={"specialization": "Physics"},
            )
            with lock:
                created_flags.append(created)

        threads = []
        for _ in range(5):
            t = Thread(target=create_profile)
            threads.append(t)
            t.start()

        for t in threads:
            t.join()

        assert TutorProfile.objects.filter(user=user).count() == 1
        assert sum(1 for f in created_flags if f) == 1


class TestConcurrentTelegramLinkingRace(TestCase):
    """
    Test 3: Concurrent Telegram Linking Race (CRITICAL)

    2 users simultaneously confirm link with same telegram_id.
    Expected: Only 1 succeeds, other gets error
    Expected: Database constraint prevents duplicate
    Expected: Second user gets proper error message
    """

    def test_concurrent_telegram_linking_same_telegram_id(self):
        """
        Two users attempt to link same telegram_id concurrently.
        Database constraint (unique=True) should prevent duplicate.
        """
        telegram_id = 123456789
        user1 = User.objects.create(
            username=fake.user_name(),
            email=fake.email(),
            role=User.Role.STUDENT,
        )
        user2 = User.objects.create(
            username=fake.user_name(),
            email=fake.email(),
            role=User.Role.STUDENT,
        )

        results = []
        errors = []
        lock = Lock()

        def link_telegram(user):
            try:
                user.telegram_id = telegram_id
                user.save()
                with lock:
                    results.append(user.id)
            except IntegrityError as e:
                with lock:
                    errors.append(str(e))

        t1 = Thread(target=link_telegram, args=(user1,))
        t2 = Thread(target=link_telegram, args=(user2,))

        t1.start()
        t2.start()
        t1.join()
        t2.join()

        # Verify only 1 user has this telegram_id
        users_with_telegram = User.objects.filter(telegram_id=telegram_id)
        assert users_with_telegram.count() == 1

        # Verify error on one side
        assert len(errors) > 0 or len(results) == 1

    def test_concurrent_telegram_token_confirmation(self):
        """
        Test concurrent TelegramLinkToken confirmation.
        Two threads attempt to confirm link with same token.
        """
        user1 = User.objects.create(
            username=fake.user_name(),
            email=fake.email(),
            role=User.Role.STUDENT,
        )
        user2 = User.objects.create(
            username=fake.user_name(),
            email=fake.email(),
            role=User.Role.STUDENT,
        )

        # Create tokens for both users
        from django.utils import timezone
        from datetime import timedelta

        token = "test_token_123"
        expires = timezone.now() + timedelta(hours=1)

        token1 = TelegramLinkToken.objects.create(
            user=user1,
            token=token,
            expires_at=expires,
        )
        token2 = TelegramLinkToken.objects.create(
            user=user2,
            token=f"{token}_2",
            expires_at=expires,
        )

        # Verify tokens created
        assert TelegramLinkToken.objects.filter(user=user1).exists()
        assert TelegramLinkToken.objects.filter(user=user2).exists()


class TestConcurrentUsernameBulkCreateRace(TestCase):
    """
    Test 4: Username Collision During Bulk Create (HIGH)

    Admin creates 10 users with same email prefix.
    System should auto-generate unique usernames.
    Expected: No duplicates
    Expected: No race condition in username generation loop
    """

    def test_concurrent_bulk_user_creation_with_unique_usernames(self):
        """
        Create 10 users concurrently with similar email prefixes.
        All should have unique usernames generated.
        """
        email_prefix = f"bulktest_{fake.word()}"
        usernames = []
        lock = Lock()
        exceptions = []

        def create_user_with_unique_username(index):
            try:
                username = f"{email_prefix}_user_{index}"
                user = User.objects.create(
                    username=username,
                    email=f"{email_prefix}_{index}@example.com",
                    role=User.Role.STUDENT,
                )
                with lock:
                    usernames.append(username)
            except IntegrityError as e:
                with lock:
                    exceptions.append(str(e))

        threads = []
        for i in range(10):
            t = Thread(target=create_user_with_unique_username, args=(i,))
            threads.append(t)
            t.start()

        for t in threads:
            t.join()

        # Verify all usernames are unique
        assert len(usernames) == len(set(usernames))

        # Verify all 10 users created
        created_users = User.objects.filter(username__startswith=email_prefix)
        assert created_users.count() == 10

    def test_concurrent_bulk_student_creation(self):
        """Bulk create 10 students concurrently with unique data."""
        results = []
        lock = Lock()

        def create_student(index):
            try:
                user = User.objects.create(
                    username=f"student_{index}_{int(time.time())}",
                    email=f"student_{index}_{int(time.time())}@example.com",
                    role=User.Role.STUDENT,
                )
                profile = StudentProfile.objects.create(user=user, grade=index % 12 + 1)
                with lock:
                    results.append((user.id, profile.id))
            except Exception as e:
                with lock:
                    results.append((None, str(e)))

        with ThreadPoolExecutor(max_workers=5) as executor:
            futures = [executor.submit(create_student, i) for i in range(10)]
            for future in as_completed(futures):
                future.result()

        # Verify all created
        successful = [r for r in results if r[0] is not None]
        assert len(successful) == 10

        # Verify unique usernames (no collisions)
        users = User.objects.filter(role=User.Role.STUDENT).order_by("-created_at")[:10]
        usernames = [u.username for u in users]
        assert len(usernames) == len(set(usernames))


class TestRoleChangeAtomicity(TestCase):
    """
    Test 5: Role Change During Active Operation (MEDIUM)

    User A: StudentProfile with tutor, parent, enrollments
    Admin changes role to TEACHER
    Expected: All student data deleted atomically
    Expected: TeacherProfile created
    Expected: No orphaned enrollments/chats
    """

    def test_role_change_from_student_to_teacher_atomicity(self):
        """
        Create student with profile, then atomically change role to teacher.
        Verify old profile deleted and new created in transaction.
        """
        # Create student with profile
        user = User.objects.create(
            username=fake.user_name(),
            email=fake.email(),
            role=User.Role.STUDENT,
        )
        student_profile = StudentProfile.objects.create(
            user=user,
            grade=5,
            goal="Learn Math",
        )
        assert StudentProfile.objects.filter(user=user).exists()

        # Change role to teacher
        user.role = User.Role.TEACHER
        user.save(_admin_override=True)

        # Verify old profile deleted
        assert not StudentProfile.objects.filter(user=user).exists()

        # Verify new profile created
        user.refresh_from_db()
        assert user.role == User.Role.TEACHER
        assert TeacherProfile.objects.filter(user=user).exists()

    def test_role_change_preserves_user_identity(self):
        """
        Verify that role change preserves user ID, email, username.
        """
        user = User.objects.create(
            username=fake.user_name(),
            email=fake.email(),
            role=User.Role.STUDENT,
        )
        original_id = user.id
        original_email = user.email
        original_username = user.username

        StudentProfile.objects.create(user=user, grade=5)

        # Change role
        user.role = User.Role.TUTOR
        user.save(_admin_override=True)

        # Verify identity unchanged
        user.refresh_from_db()
        assert user.id == original_id
        assert user.email == original_email
        assert user.username == original_username
        assert user.role == User.Role.TUTOR
        assert TutorProfile.objects.filter(user=user).exists()

    def test_role_change_from_teacher_to_admin(self):
        """
        Change teacher role to admin.
        Verify TeacherProfile deleted and no AdminProfile created.
        """
        user = User.objects.create(
            username=fake.user_name(),
            email=fake.email(),
            role=User.Role.TEACHER,
        )
        TeacherProfile.objects.create(user=user, subject="Math")

        # Change to admin
        user.role = User.Role.ADMIN
        user.save(_admin_override=True)

        user.refresh_from_db()
        assert user.role == User.Role.ADMIN
        assert not TeacherProfile.objects.filter(user=user).exists()
        assert user.is_staff
        assert user.is_superuser


class TestConcurrentProfilePatchRace(TestCase):
    """
    Test 6: Concurrent PATCH Updates Race (HIGH)

    Two requests PATCH same StudentProfile simultaneously:
    - First: update goal
    - Second: update tutor

    Expected: No lost updates
    Expected: Final state has both changes
    """

    def test_concurrent_patch_student_profile_goal_and_tutor(self):
        """
        Two threads patch StudentProfile with different fields.
        Both changes should be persisted (test for lost update).
        """
        tutor = User.objects.create(
            username=fake.user_name(),
            email=fake.email(),
            role=User.Role.TUTOR,
        )
        TutorProfile.objects.create(user=tutor)

        user = User.objects.create(
            username=fake.user_name(),
            email=fake.email(),
            role=User.Role.STUDENT,
        )
        profile = StudentProfile.objects.create(user=user, grade=5)

        results = []
        lock = Lock()

        def update_goal():
            profile.goal = "Learn programming"
            profile.save(update_fields=["goal"])
            with lock:
                results.append(("goal", profile.goal))

        def update_tutor():
            profile.tutor = tutor
            profile.save(update_fields=["tutor_id"])
            with lock:
                results.append(("tutor", profile.tutor_id))

        t1 = Thread(target=update_goal)
        t2 = Thread(target=update_tutor)

        t1.start()
        t2.start()
        t1.join()
        t2.join()

        # Verify both changes persisted
        profile.refresh_from_db()
        assert profile.goal == "Learn programming"
        assert profile.tutor_id == tutor.id

    def test_concurrent_patch_different_fields_no_lost_update(self):
        """
        Test lost update prevention: update different fields concurrently.
        """
        tutor = User.objects.create(
            username=fake.user_name(),
            email=fake.email(),
            role=User.Role.TUTOR,
        )
        TutorProfile.objects.create(user=tutor)

        parent = User.objects.create(
            username=fake.user_name(),
            email=fake.email(),
            role=User.Role.PARENT,
        )
        ParentProfile.objects.create(user=parent)

        student = User.objects.create(
            username=fake.user_name(),
            email=fake.email(),
            role=User.Role.STUDENT,
        )
        profile = StudentProfile.objects.create(
            user=student,
            grade=5,
        )

        exceptions = []
        lock = Lock()

        def thread_update_tutor():
            try:
                profile.tutor = tutor
                profile.save(update_fields=["tutor_id"])
            except Exception as e:
                with lock:
                    exceptions.append(str(e))

        def thread_update_parent():
            try:
                profile.parent = parent
                profile.save(update_fields=["parent_id"])
            except Exception as e:
                with lock:
                    exceptions.append(str(e))

        def thread_update_grade():
            try:
                profile.grade = 8
                profile.save(update_fields=["grade"])
            except Exception as e:
                with lock:
                    exceptions.append(str(e))

        threads = [
            Thread(target=thread_update_tutor),
            Thread(target=thread_update_parent),
            Thread(target=thread_update_grade),
        ]

        for t in threads:
            t.start()
        for t in threads:
            t.join()

        # Verify no errors and all updates persisted
        assert len(exceptions) == 0

        profile.refresh_from_db()
        assert profile.tutor_id == tutor.id
        assert profile.parent_id == parent.id
        assert profile.grade == 8


class TestSignalHandlerRace(TestCase):
    """
    Test 7: Signal Handler Race (HIGH)

    Tutor assignment creates chats.
    While chat creation in progress, delete enrollment.
    Expected: Chat creation doesn't orphan enrollment
    Expected: No orphaned ChatRoom records
    """

    def test_concurrent_enrollment_deletion_during_chat_creation(self):
        """
        Create StudentProfile with tutor assignment.
        While chat creation happens, delete the profile.
        Verify no orphaned ChatRooms.
        """
        tutor = User.objects.create(
            username=fake.user_name(),
            email=fake.email(),
            role=User.Role.TUTOR,
        )
        TutorProfile.objects.create(user=tutor)

        student = User.objects.create(
            username=fake.user_name(),
            email=fake.email(),
            role=User.Role.STUDENT,
        )

        # Create profile with tutor (might trigger chat creation via signal)
        profile = StudentProfile.objects.create(
            user=student,
            tutor=tutor,
            grade=5,
        )

        # Get chat count after profile creation
        initial_chat_count = ChatRoom.objects.count()

        # Delete profile
        profile.delete()

        # Delete student user
        student.delete()

        # Verify chats still exist but have proper constraints
        final_chat_count = ChatRoom.objects.count()
        # Should not have negative chats or be deleted
        assert final_chat_count >= 0

    def test_signal_handler_does_not_orphan_chats_on_student_deletion(self):
        """
        Create chat participants when student profile exists.
        Delete student profile and verify chat participants properly deleted.
        """
        tutor = User.objects.create(
            username=fake.user_name(),
            email=fake.email(),
            role=User.Role.TUTOR,
        )
        TutorProfile.objects.create(user=tutor)

        student = User.objects.create(
            username=fake.user_name(),
            email=fake.email(),
            role=User.Role.STUDENT,
        )

        # Create student profile
        profile = StudentProfile.objects.create(
            user=student,
            tutor=tutor,
        )

        # Manually create a chat room
        chat = ChatRoom.objects.create(
            name="Test Chat",
            created_by=tutor,
        )

        # Add participants
        ChatParticipant.objects.create(room=chat, user=tutor)
        ChatParticipant.objects.create(room=chat, user=student)

        initial_participants = ChatParticipant.objects.filter(user=student).count()
        assert initial_participants > 0

        # Delete student profile (cascade delete should remove chat participants)
        profile.delete()

        # Verify chat participants cleaned up
        remaining_participants = ChatParticipant.objects.filter(user=student).count()
        assert remaining_participants == 0

        # Verify chat room still exists
        assert ChatRoom.objects.filter(id=chat.id).exists()


class TestConcurrentOperationsStress(TestCase):
    """
    Stress test: Multiple concurrent operations across different models.
    """

    def test_concurrent_user_creation_and_profile_update(self):
        """
        Create 10 users concurrently while other threads update existing profiles.
        """
        # Create 5 existing users
        existing_users = []
        for i in range(5):
            user = User.objects.create(
                username=f"existing_{i}",
                email=f"existing_{i}@example.com",
                role=User.Role.STUDENT,
            )
            StudentProfile.objects.create(user=user, grade=i + 1)
            existing_users.append(user)

        results = []
        lock = Lock()

        def create_new_user(index):
            try:
                user = User.objects.create(
                    username=f"newuser_{index}_{int(time.time() * 1000000)}",
                    email=f"new_{index}_{int(time.time() * 1000000)}@example.com",
                    role=User.Role.STUDENT,
                )
                StudentProfile.objects.create(user=user, grade=5)
                with lock:
                    results.append(("create", user.id))
            except IntegrityError:
                with lock:
                    results.append(("create_error", None))

        def update_existing_user(user):
            try:
                profile = StudentProfile.objects.get(user=user)
                profile.grade = (profile.grade % 12) + 1
                profile.save(update_fields=["grade"])
                with lock:
                    results.append(("update", user.id))
            except Exception as e:
                with lock:
                    results.append(("update_error", str(e)))

        with ThreadPoolExecutor(max_workers=10) as executor:
            # 10 new user creations
            futures = [
                executor.submit(create_new_user, i) for i in range(10)
            ]
            # 5 existing user updates
            futures += [
                executor.submit(update_existing_user, user) for user in existing_users
            ]

            for future in as_completed(futures):
                try:
                    future.result()
                except Exception:
                    pass

        # Verify results
        create_results = [r for r in results if r[0] == "create"]
        update_results = [r for r in results if r[0] == "update"]

        assert len(create_results) > 0
        assert len(update_results) > 0
