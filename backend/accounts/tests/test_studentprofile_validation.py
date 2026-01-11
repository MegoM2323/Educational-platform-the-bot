"""
Tests for StudentProfile validation - tutor and parent role constraints.

Tests enforce:
1. Hard validation in StudentProfile.clean() method
2. Database constraints via CheckConstraint (0025 migration)
3. Serializer validation in StudentProfileUpdateSerializer
4. Prevention of invalid role assignments
"""

from django.test import TestCase
from django.core.exceptions import ValidationError
from rest_framework.test import APIRequestFactory
from rest_framework import serializers as rf_serializers

from accounts.models import User, StudentProfile
from accounts.serializers import StudentProfileUpdateSerializer


class StudentProfileValidationTestCase(TestCase):
    """Test StudentProfile validation for tutor and parent roles."""

    def setUp(self):
        """Create test users with different roles."""
        self.student = User.objects.create_user(
            username="student1",
            email="student@example.com",
            password="password123",
            role=User.Role.STUDENT,
            is_active=True,
        )

        self.tutor = User.objects.create_user(
            username="tutor1",
            email="tutor@example.com",
            password="password123",
            role=User.Role.TUTOR,
            is_active=True,
        )

        self.parent = User.objects.create_user(
            username="parent1",
            email="parent@example.com",
            password="password123",
            role=User.Role.PARENT,
            is_active=True,
        )

        from accounts.models import ParentProfile

        ParentProfile.objects.create(user=self.parent)

        self.inactive_tutor = User.objects.create_user(
            username="tutor_inactive",
            email="tutor_inactive@example.com",
            password="password123",
            role=User.Role.TUTOR,
            is_active=False,
        )

        self.invalid_role_user = User.objects.create_user(
            username="teacher1",
            email="teacher@example.com",
            password="password123",
            role=User.Role.TEACHER,
            is_active=True,
        )

        self.student_profile = StudentProfile.objects.create(user=self.student)

    def test_valid_tutor_assignment(self):
        """Test that StudentProfile accepts valid tutor (role=TUTOR, is_active=True)."""
        self.student_profile.tutor = self.tutor
        self.student_profile.clean()
        self.student_profile.save()

        refreshed = StudentProfile.objects.get(id=self.student_profile.id)
        self.assertEqual(refreshed.tutor.id, self.tutor.id)

    def test_invalid_tutor_role_raises_error(self):
        """Test that StudentProfile rejects tutor with wrong role."""
        self.student_profile.tutor = self.invalid_role_user
        with self.assertRaises(ValidationError) as ctx:
            self.student_profile.clean()

        self.assertIn("tutor", ctx.exception.message_dict)
        self.assertIn("TEACHER", str(ctx.exception))

    def test_inactive_tutor_raises_error(self):
        """Test that StudentProfile rejects inactive tutor."""
        self.student_profile.tutor = self.inactive_tutor
        with self.assertRaises(ValidationError) as ctx:
            self.student_profile.clean()

        self.assertIn("tutor", ctx.exception.message_dict)
        self.assertIn("активным", str(ctx.exception).lower())

    def test_self_tutor_assignment_raises_error(self):
        """Test that student cannot assign themselves as tutor."""
        student_with_tutor_role = User.objects.create_user(
            username="dual_role",
            email="dual@example.com",
            password="password123",
            role=User.Role.TUTOR,
            is_active=True,
        )

        student_profile = StudentProfile.objects.create(user=student_with_tutor_role)
        student_profile.tutor = student_with_tutor_role

        with self.assertRaises(ValidationError) as ctx:
            student_profile.clean()

        self.assertIn("tutor", ctx.exception.message_dict)
        self.assertIn("не может быть своим тьютором", str(ctx.exception))

    def test_valid_parent_assignment(self):
        """Test that StudentProfile accepts valid parent (role=PARENT, is_active=True)."""
        self.student_profile.parent = self.parent
        self.student_profile.clean()
        self.student_profile.save()

        refreshed = StudentProfile.objects.get(id=self.student_profile.id)
        self.assertEqual(refreshed.parent.id, self.parent.id)

    def test_invalid_parent_role_raises_error(self):
        """Test that StudentProfile rejects parent with wrong role."""
        self.student_profile.parent = self.invalid_role_user
        with self.assertRaises(ValidationError) as ctx:
            self.student_profile.clean()

        self.assertIn("parent", ctx.exception.message_dict)
        self.assertIn("TEACHER", str(ctx.exception))

    def test_inactive_parent_raises_error(self):
        """Test that StudentProfile rejects inactive parent."""
        inactive_parent = User.objects.create_user(
            username="parent_inactive",
            email="parent_inactive@example.com",
            password="password123",
            role=User.Role.PARENT,
            is_active=False,
        )
        from accounts.models import ParentProfile

        ParentProfile.objects.create(user=inactive_parent)

        self.student_profile.parent = inactive_parent
        with self.assertRaises(ValidationError) as ctx:
            self.student_profile.clean()

        self.assertIn("parent", ctx.exception.message_dict)
        self.assertIn("активным", str(ctx.exception).lower())

    def test_null_tutor_is_valid(self):
        """Test that NULL tutor is valid."""
        self.student_profile.tutor = None
        self.student_profile.clean()
        self.student_profile.save()

        refreshed = StudentProfile.objects.get(id=self.student_profile.id)
        self.assertIsNone(refreshed.tutor)

    def test_null_parent_is_valid(self):
        """Test that NULL parent is valid."""
        self.student_profile.parent = None
        self.student_profile.clean()
        self.student_profile.save()

        refreshed = StudentProfile.objects.get(id=self.student_profile.id)
        self.assertIsNone(refreshed.parent)

    def test_both_tutor_and_parent_assigned(self):
        """Test that both tutor and parent can be assigned simultaneously."""
        self.student_profile.tutor = self.tutor
        self.student_profile.parent = self.parent
        self.student_profile.clean()
        self.student_profile.save()

        refreshed = StudentProfile.objects.get(id=self.student_profile.id)
        self.assertEqual(refreshed.tutor.id, self.tutor.id)
        self.assertEqual(refreshed.parent.id, self.parent.id)


class StudentProfileSerializerValidationTestCase(TestCase):
    """Test StudentProfileUpdateSerializer validation."""

    def setUp(self):
        """Create test data."""
        self.student = User.objects.create_user(
            username="student1",
            email="student@example.com",
            password="password123",
            role=User.Role.STUDENT,
            is_active=True,
        )

        self.tutor = User.objects.create_user(
            username="tutor1",
            email="tutor@example.com",
            password="password123",
            role=User.Role.TUTOR,
            is_active=True,
        )

        self.parent = User.objects.create_user(
            username="parent1",
            email="parent@example.com",
            password="password123",
            role=User.Role.PARENT,
            is_active=True,
        )

        from accounts.models import ParentProfile

        ParentProfile.objects.create(user=self.parent)

        self.admin = User.objects.create_user(
            username="admin",
            email="admin@example.com",
            password="password123",
            role=User.Role.ADMIN,
            is_staff=True,
            is_superuser=True,
        )

        self.student_profile = StudentProfile.objects.create(user=self.student)
        self.factory = APIRequestFactory()

    def test_serializer_accepts_valid_tutor(self):
        """Test that serializer accepts valid tutor assignment."""
        request = self.factory.patch("/")
        request.user = self.admin

        serializer = StudentProfileUpdateSerializer(
            self.student_profile,
            data={"tutor": self.tutor.id},
            partial=True,
            context={"request": request},
        )

        self.assertTrue(serializer.is_valid(), serializer.errors)
        instance = serializer.save()
        self.assertEqual(instance.tutor.id, self.tutor.id)

    def test_serializer_rejects_tutor_with_invalid_role(self):
        """Test that serializer rejects tutor with invalid role."""
        invalid_user = User.objects.create_user(
            username="teacher",
            email="teacher@example.com",
            password="password123",
            role=User.Role.TEACHER,
            is_active=True,
        )

        request = self.factory.patch("/")
        request.user = self.admin

        serializer = StudentProfileUpdateSerializer(
            self.student_profile,
            data={"tutor": invalid_user.id},
            partial=True,
            context={"request": request},
        )

        self.assertFalse(serializer.is_valid())
        self.assertIn("tutor", serializer.errors)

    def test_serializer_rejects_inactive_tutor(self):
        """Test that serializer rejects inactive tutor."""
        inactive_tutor = User.objects.create_user(
            username="tutor_inactive",
            email="tutor_inactive@example.com",
            password="password123",
            role=User.Role.TUTOR,
            is_active=False,
        )

        request = self.factory.patch("/")
        request.user = self.admin

        serializer = StudentProfileUpdateSerializer(
            self.student_profile,
            data={"tutor": inactive_tutor.id},
            partial=True,
            context={"request": request},
        )

        self.assertFalse(serializer.is_valid())
        self.assertIn("tutor", serializer.errors)

    def test_serializer_accepts_null_tutor(self):
        """Test that serializer accepts null tutor (unassignment)."""
        self.student_profile.tutor = self.tutor
        self.student_profile.save()

        request = self.factory.patch("/")
        request.user = self.admin

        serializer = StudentProfileUpdateSerializer(
            self.student_profile,
            data={"tutor": None},
            partial=True,
            context={"request": request},
        )

        self.assertTrue(serializer.is_valid(), serializer.errors)
        instance = serializer.save()
        self.assertIsNone(instance.tutor)

    def test_serializer_accepts_valid_parent(self):
        """Test that serializer accepts valid parent assignment."""
        request = self.factory.patch("/")
        request.user = self.admin

        serializer = StudentProfileUpdateSerializer(
            self.student_profile,
            data={"parent": self.parent.id},
            partial=True,
            context={"request": request},
        )

        self.assertTrue(serializer.is_valid(), serializer.errors)
        instance = serializer.save()
        self.assertEqual(instance.parent.id, self.parent.id)

    def test_serializer_rejects_parent_with_invalid_role(self):
        """Test that serializer rejects parent with invalid role."""
        invalid_parent = User.objects.create_user(
            username="teacher_parent",
            email="teacher_parent@example.com",
            password="password123",
            role=User.Role.TEACHER,
            is_active=True,
        )

        request = self.factory.patch("/")
        request.user = self.admin

        serializer = StudentProfileUpdateSerializer(
            self.student_profile,
            data={"parent": invalid_parent.id},
            partial=True,
            context={"request": request},
        )

        self.assertFalse(serializer.is_valid())
        self.assertIn("parent", serializer.errors)

    def test_serializer_calls_model_clean(self):
        """Test that serializer calls model.clean() for comprehensive validation."""
        parent_without_profile = User.objects.create_user(
            username="orphan_parent",
            email="orphan@example.com",
            password="password123",
            role=User.Role.PARENT,
            is_active=True,
        )

        request = self.factory.patch("/")
        request.user = self.admin

        serializer = StudentProfileUpdateSerializer(
            self.student_profile,
            data={"parent": parent_without_profile.id},
            partial=True,
            context={"request": request},
        )

        self.assertFalse(serializer.is_valid())
        self.assertIn("parent", serializer.errors)
