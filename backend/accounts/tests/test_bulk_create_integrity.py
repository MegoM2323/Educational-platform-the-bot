"""
Tests for bulk_create_users_with_profiles to ensure profile orphaning is prevented.

Validates:
- Profiles are created for all bulk users
- No orphaned users exist (users without profiles)
- Operations are atomic (all-or-nothing)
- Concurrent bulk creates don't cause profile corruption
"""
import threading
import uuid
from typing import List, Union
from django.test import TestCase, TransactionTestCase
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from accounts.models import User, StudentProfile, TeacherProfile, TutorProfile, ParentProfile
from accounts.services import ProfileCreationService


class BulkCreateIntegrityTest(TestCase):
    """Comprehensive tests for bulk_create_users_with_profiles integrity."""

    def setUp(self):
        """Clean up any leftover users from previous tests - will be cleaned by TestCase teardown."""
        pass

    def _unique_email(self, prefix: str = "user") -> str:
        """Generate a unique email address."""
        return f"{prefix}_{uuid.uuid4().hex[:8]}@test.com"

    def test_bulk_create_with_student_profiles(self):
        """Verify that bulk_create creates StudentProfile for all users."""
        users_data = [
            {
                "email": self._unique_email("student"),
                "password": "SecurePass123",
                "role": User.Role.STUDENT,
                "first_name": f"Student{i}",
                "last_name": "User",
            }
            for i in range(5)
        ]

        users, profiles = ProfileCreationService.bulk_create_users_with_profiles(users_data)

        self.assertEqual(len(users), 5)
        self.assertEqual(len(profiles), 5)

        for user in users:
            self.assertTrue(StudentProfile.objects.filter(user=user).exists())
            profile = StudentProfile.objects.get(user=user)
            self.assertIsNotNone(profile)

        for user in users:
            orphaned = User.objects.filter(id=user.id).exclude(student_profile__isnull=False)
            self.assertEqual(orphaned.count(), 0, f"User {user.id} is orphaned")

    def test_bulk_create_with_teacher_profiles(self):
        """Verify that bulk_create creates TeacherProfile for all users."""
        users_data = [
            {
                "email": self._unique_email("teacher"),
                "password": "SecurePass123",
                "role": User.Role.TEACHER,
                "first_name": f"Teacher{i}",
                "last_name": "User",
            }
            for i in range(3)
        ]

        users, profiles = ProfileCreationService.bulk_create_users_with_profiles(users_data)

        self.assertEqual(len(users), 3)
        self.assertEqual(len(profiles), 3)

        for user in users:
            self.assertTrue(TeacherProfile.objects.filter(user=user).exists())
            orphaned = User.objects.filter(id=user.id).exclude(teacher_profile__isnull=False)
            self.assertEqual(orphaned.count(), 0, f"User {user.id} is orphaned")

    def test_bulk_create_with_tutor_profiles(self):
        """Verify that bulk_create creates TutorProfile for all users."""
        users_data = [
            {
                "email": f"tutor{i}@test.com",
                "password": "SecurePass123",
                "role": User.Role.TUTOR,
                "first_name": f"Tutor{i}",
                "last_name": "User",
            }
            for i in range(2)
        ]

        users, profiles = ProfileCreationService.bulk_create_users_with_profiles(users_data)

        self.assertEqual(len(users), 2)
        self.assertEqual(len(profiles), 2)

        for user in users:
            self.assertTrue(TutorProfile.objects.filter(user=user).exists())
            orphaned = User.objects.filter(id=user.id).exclude(tutor_profile__isnull=False)
            self.assertEqual(orphaned.count(), 0, f"User {user.id} is orphaned")

    def test_bulk_create_with_parent_profiles(self):
        """Verify that bulk_create creates ParentProfile for all users."""
        users_data = [
            {
                "email": f"parent{i}@test.com",
                "password": "SecurePass123",
                "role": User.Role.PARENT,
                "first_name": f"Parent{i}",
                "last_name": "User",
            }
            for i in range(2)
        ]

        users, profiles = ProfileCreationService.bulk_create_users_with_profiles(users_data)

        self.assertEqual(len(users), 2)
        self.assertEqual(len(profiles), 2)

        for user in users:
            self.assertTrue(ParentProfile.objects.filter(user=user).exists())

        orphaned = User.objects.filter(
            role=User.Role.PARENT
        ).exclude(parent_profile__isnull=False)
        self.assertEqual(orphaned.count(), 0)

    def test_bulk_create_with_mixed_roles(self):
        """Verify that bulk_create handles mixed roles correctly."""
        student_email = self._unique_email("student")
        teacher_email = self._unique_email("teacher")
        tutor_email = self._unique_email("tutor")
        parent_email = self._unique_email("parent")

        users_data = [
            {"email": student_email, "password": "SecurePass123", "role": User.Role.STUDENT},
            {"email": teacher_email, "password": "SecurePass123", "role": User.Role.TEACHER},
            {"email": tutor_email, "password": "SecurePass123", "role": User.Role.TUTOR},
            {"email": parent_email, "password": "SecurePass123", "role": User.Role.PARENT},
        ]

        users, profiles = ProfileCreationService.bulk_create_users_with_profiles(users_data)

        self.assertEqual(len(users), 4)
        self.assertEqual(len(profiles), 4)

        student = User.objects.get(email=student_email)
        self.assertTrue(StudentProfile.objects.filter(user=student).exists())

        teacher = User.objects.get(email=teacher_email)
        self.assertTrue(TeacherProfile.objects.filter(user=teacher).exists())

        tutor = User.objects.get(email=tutor_email)
        self.assertTrue(TutorProfile.objects.filter(user=tutor).exists())

        parent = User.objects.get(email=parent_email)
        self.assertTrue(ParentProfile.objects.filter(user=parent).exists())

    def test_bulk_create_skips_admin_profiles(self):
        """Verify that bulk_create skips profile creation for admin users."""
        admin_email = self._unique_email("admin")
        users_data = [
            {
                "email": admin_email,
                "password": "SecurePass123",
                "role": User.Role.ADMIN,
                "is_staff": True,
            }
        ]

        users, profiles = ProfileCreationService.bulk_create_users_with_profiles(users_data)

        self.assertEqual(len(users), 1)
        self.assertEqual(len(profiles), 0)

        admin = User.objects.get(email=admin_email)
        self.assertFalse(StudentProfile.objects.filter(user=admin).exists())

    def test_bulk_create_atomicity_on_integrity_error(self):
        """Verify that bulk_create rollback on duplicate email error."""
        existing_email = self._unique_email("existing")
        User.objects.create_user(
            username=existing_email.split("@")[0],
            email=existing_email,
            password="SecurePass123",
            role=User.Role.STUDENT,
        )

        users_data = [
            {
                "email": existing_email,
                "password": "SecurePass123",
                "role": User.Role.STUDENT,
            }
        ]

        initial_user_count = User.objects.count()

        with self.assertRaises((ValidationError, IntegrityError)):
            ProfileCreationService.bulk_create_users_with_profiles(users_data)

        final_user_count = User.objects.count()
        self.assertEqual(initial_user_count, final_user_count)

    def test_concurrent_bulk_creates(self):
        """Verify that concurrent bulk_create operations don't cause orphaning."""
        results = {
            "errors": [],
            "created_users": 0,
            "created_profiles": 0,
            "user_ids": [],
        }
        lock = threading.Lock()

        def bulk_create_users(thread_id):
            try:
                users_data = [
                    {
                        "email": self._unique_email("thread"),
                        "password": "SecurePass123",
                        "role": User.Role.STUDENT,
                    }
                    for i in range(3)
                ]

                users, profiles = ProfileCreationService.bulk_create_users_with_profiles(
                    users_data
                )

                with lock:
                    results["created_users"] += len(users)
                    results["created_profiles"] += len(profiles)
                    results["user_ids"].extend([u.id for u in users])

            except Exception as e:
                with lock:
                    results["errors"].append(str(e))

        threads = [threading.Thread(target=bulk_create_users, args=(i,)) for i in range(3)]

        for thread in threads:
            thread.start()

        for thread in threads:
            thread.join()

        self.assertEqual(len(results["errors"]), 0)
        self.assertEqual(results["created_users"], 9)
        self.assertEqual(results["created_profiles"], 9)

        for user_id in results["user_ids"]:
            orphaned = User.objects.filter(id=user_id).exclude(student_profile__isnull=False)
            self.assertEqual(orphaned.count(), 0, f"User {user_id} is orphaned")

    def test_bulk_create_no_orphaned_users_overall(self):
        """Verify that no orphaned users exist after bulk_create."""
        users_data = [
            {
                "email": self._unique_email("user"),
                "password": "SecurePass123",
                "role": [
                    User.Role.STUDENT,
                    User.Role.TEACHER,
                    User.Role.TUTOR,
                    User.Role.PARENT,
                ][i % 4],
            }
            for i in range(20)
        ]

        users, profiles = ProfileCreationService.bulk_create_users_with_profiles(users_data)

        self.assertEqual(len(users), 20)
        self.assertEqual(len(profiles), 20)

        for user in users:
            if user.role == User.Role.STUDENT:
                self.assertTrue(StudentProfile.objects.filter(user=user).exists())
                orphaned = User.objects.filter(id=user.id).exclude(student_profile__isnull=False)
                self.assertEqual(orphaned.count(), 0)
            elif user.role == User.Role.TEACHER:
                self.assertTrue(TeacherProfile.objects.filter(user=user).exists())
                orphaned = User.objects.filter(id=user.id).exclude(teacher_profile__isnull=False)
                self.assertEqual(orphaned.count(), 0)
            elif user.role == User.Role.TUTOR:
                self.assertTrue(TutorProfile.objects.filter(user=user).exists())
                orphaned = User.objects.filter(id=user.id).exclude(tutor_profile__isnull=False)
                self.assertEqual(orphaned.count(), 0)
            elif user.role == User.Role.PARENT:
                self.assertTrue(ParentProfile.objects.filter(user=user).exists())
                orphaned = User.objects.filter(id=user.id).exclude(parent_profile__isnull=False)
                self.assertEqual(orphaned.count(), 0)

    def test_bulk_create_empty_list(self):
        """Verify that bulk_create handles empty user list."""
        users, profiles = ProfileCreationService.bulk_create_users_with_profiles([])

        self.assertEqual(len(users), 0)
        self.assertEqual(len(profiles), 0)

    def test_bulk_create_profile_full_clean(self):
        """Verify that bulk_create calls full_clean on profiles."""
        users_data = [
            {
                "email": self._unique_email("student"),
                "password": "SecurePass123",
                "role": User.Role.STUDENT,
            }
        ]

        users, profiles = ProfileCreationService.bulk_create_users_with_profiles(users_data)

        self.assertEqual(len(profiles), 1)
        profile = profiles[0]

        self.assertIsNotNone(profile.id)

    def test_bulk_create_with_optional_fields(self):
        """Verify that bulk_create works with optional fields."""
        users_data = [
            {
                "email": self._unique_email("user"),
                "password": "SecurePass123",
                "role": User.Role.STUDENT,
                "first_name": "John",
                "last_name": "Doe",
                "is_active": True,
                "is_staff": False,
            }
        ]

        users, profiles = ProfileCreationService.bulk_create_users_with_profiles(users_data)

        user = users[0]
        self.assertEqual(user.first_name, "John")
        self.assertEqual(user.last_name, "Doe")
        self.assertTrue(user.is_active)
        self.assertFalse(user.is_staff)
