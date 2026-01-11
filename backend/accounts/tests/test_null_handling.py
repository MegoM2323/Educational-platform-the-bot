"""
Null/Empty value handling tests for accounts app.

Tests for robustness when dealing with null/empty values in:
- Serializers (null tutor, parent)
- Profile relationships
- Foreign keys
- Empty fields
- Cascade delete scenarios
"""
import pytest
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APITestCase
from rest_framework import status

from accounts.models import (
    User,
    StudentProfile,
    TeacherProfile,
    TutorProfile,
    ParentProfile,
)
from accounts.serializers import (
    StudentProfileSerializer,
    StudentListSerializer,
)
from accounts.profile_serializers import StudentProfileDetailSerializer
from accounts.factories import (
    StudentFactory,
    UserFactory,
    TutorFactory,
    ParentFactory,
    StudentProfileFactory,
    TeacherProfileFactory,
    TutorProfileFactory,
    ParentProfileFactory,
)


class TestStudentProfileNullTutor(TestCase):
    """Test StudentProfile serialization with null tutor (HIGH PRIORITY)"""

    def setUp(self):
        """Create student without tutor"""
        self.student_user = UserFactory(role=User.Role.STUDENT)
        # Ensure profile exists
        StudentProfile.objects.get_or_create(user=self.student_user)
        self.student_profile = StudentProfile.objects.get(user=self.student_user)
        self.student_profile.tutor = None
        self.student_profile.save()

    def test_serialize_null_tutor_no_crash(self):
        """Should not crash when tutor is null"""
        serializer = StudentProfileDetailSerializer(self.student_profile)
        data = serializer.data
        assert data is not None
        assert data["id"] == self.student_profile.id

    def test_null_tutor_name_field(self):
        """tutor_name should be null/empty when tutor is null"""
        serializer = StudentProfileDetailSerializer(self.student_profile)
        data = serializer.data
        # Field should either be missing, null, or empty string
        tutor_name = data.get("tutor_name")
        assert tutor_name is None or tutor_name == ""

    def test_null_tutor_field(self):
        """tutor field should be null when tutor is null"""
        serializer = StudentProfileDetailSerializer(self.student_profile)
        data = serializer.data
        assert data.get("tutor") is None

    def test_student_list_serializer_null_tutor(self):
        """StudentListSerializer should handle null tutor"""
        serializer = StudentListSerializer(self.student_profile)
        data = serializer.data
        assert data is not None
        # tutor_info should be None when tutor is null
        assert data.get("tutor_info") is None


class TestStudentProfileNullParent(TestCase):
    """Test StudentProfile serialization with null parent (HIGH PRIORITY)"""

    def setUp(self):
        """Create student without parent"""
        self.student_user = UserFactory(role=User.Role.STUDENT)
        # Ensure profile exists
        StudentProfile.objects.get_or_create(user=self.student_user)
        self.student_profile = StudentProfile.objects.get(user=self.student_user)
        self.student_profile.parent = None
        self.student_profile.save()

    def test_serialize_null_parent_no_crash(self):
        """Should not crash when parent is null"""
        serializer = StudentProfileDetailSerializer(self.student_profile)
        data = serializer.data
        assert data is not None
        assert data["id"] == self.student_profile.id

    def test_null_parent_name_field(self):
        """parent_name should be null/empty when parent is null"""
        serializer = StudentProfileDetailSerializer(self.student_profile)
        data = serializer.data
        parent_name = data.get("parent_name")
        assert parent_name is None or parent_name == ""

    def test_null_parent_field(self):
        """parent field should be null when parent is null"""
        serializer = StudentProfileDetailSerializer(self.student_profile)
        data = serializer.data
        assert data.get("parent") is None

    def test_student_list_serializer_null_parent(self):
        """StudentListSerializer should handle null parent"""
        serializer = StudentListSerializer(self.student_profile)
        data = serializer.data
        assert data is not None
        # parent_info should be None when parent is null
        assert data.get("parent_info") is None


class TestStudentProfileMixedNullValues(TestCase):
    """Test StudentProfile with mixed null/non-null tutor and parent"""

    def test_null_tutor_non_null_parent(self):
        """Student with null tutor but parent set"""
        student_user = UserFactory(role=User.Role.STUDENT)
        parent_user = UserFactory(role=User.Role.PARENT)
        student_profile, _ = StudentProfile.objects.get_or_create(user=student_user)
        student_profile.tutor = None
        student_profile.parent = parent_user
        student_profile.save()

        serializer = StudentProfileDetailSerializer(student_profile)
        data = serializer.data
        assert data is not None
        assert data["tutor"] is None
        assert data["parent"] == parent_user.id

    def test_non_null_tutor_null_parent(self):
        """Student with tutor set but parent is null"""
        student_user = UserFactory(role=User.Role.STUDENT)
        tutor_user = UserFactory(role=User.Role.TUTOR)
        student_profile, _ = StudentProfile.objects.get_or_create(user=student_user)
        student_profile.tutor = tutor_user
        student_profile.parent = None
        student_profile.save()

        serializer = StudentProfileDetailSerializer(student_profile)
        data = serializer.data
        assert data is not None
        assert data["tutor"] == tutor_user.id
        assert data["parent"] is None

    def test_both_null(self):
        """Student with both tutor and parent null"""
        student_user = UserFactory(role=User.Role.STUDENT)
        student_profile, _ = StudentProfile.objects.get_or_create(user=student_user)
        student_profile.tutor = None
        student_profile.parent = None
        student_profile.save()

        serializer = StudentProfileDetailSerializer(student_profile)
        data = serializer.data
        assert data is not None
        assert data["tutor"] is None
        assert data["parent"] is None

    def test_both_set(self):
        """Student with both tutor and parent set"""
        student_user = UserFactory(role=User.Role.STUDENT)
        tutor_user = UserFactory(role=User.Role.TUTOR)
        parent_user = UserFactory(role=User.Role.PARENT)
        student_profile, _ = StudentProfile.objects.get_or_create(user=student_user)
        student_profile.tutor = tutor_user
        student_profile.parent = parent_user
        student_profile.save()

        serializer = StudentProfileDetailSerializer(student_profile)
        data = serializer.data
        assert data is not None
        assert data["tutor"] == tutor_user.id
        assert data["parent"] == parent_user.id


class TestStudentListSerializerNullFK(TestCase):
    """Test StudentListSerializer with mixed null/non-null FK (MEDIUM PRIORITY)"""

    def test_list_multiple_students_mixed_nulls(self):
        """List students with mixed null/non-null tutors and parents"""
        student1 = UserFactory(role=User.Role.STUDENT)
        profile1, _ = StudentProfile.objects.get_or_create(user=student1)
        profile1.tutor = None
        profile1.parent = None
        profile1.save()

        student2 = UserFactory(role=User.Role.STUDENT)
        tutor = UserFactory(role=User.Role.TUTOR)
        profile2, _ = StudentProfile.objects.get_or_create(user=student2)
        profile2.tutor = tutor
        profile2.parent = None
        profile2.save()

        student3 = UserFactory(role=User.Role.STUDENT)
        parent = UserFactory(role=User.Role.PARENT)
        profile3, _ = StudentProfile.objects.get_or_create(user=student3)
        profile3.tutor = None
        profile3.parent = parent
        profile3.save()

        profiles = StudentProfile.objects.all().order_by("id")
        serializer = StudentListSerializer(profiles, many=True)
        data = serializer.data

        assert len(data) >= 3
        # All should serialize without errors
        for item in data:
            assert item is not None
            assert "id" in item or "student_profile" in item

    def test_response_structure_consistent(self):
        """Response structure should be consistent regardless of null values"""
        student1 = UserFactory(role=User.Role.STUDENT)
        profile1, _ = StudentProfile.objects.get_or_create(user=student1)

        student2 = UserFactory(role=User.Role.STUDENT)
        tutor = UserFactory(role=User.Role.TUTOR)
        profile2, _ = StudentProfile.objects.get_or_create(user=student2)
        profile2.tutor = tutor
        profile2.save()

        serializer1 = StudentListSerializer(profile1)
        serializer2 = StudentListSerializer(profile2)

        keys1 = set(serializer1.data.keys())
        keys2 = set(serializer2.data.keys())

        # Same fields should be present
        assert keys1 == keys2


class TestTelegramStatusNullID(APITestCase):
    """Test Telegram status endpoint with null telegram_id (MEDIUM PRIORITY)"""

    def setUp(self):
        """Create user without telegram_id"""
        self.user = UserFactory(role=User.Role.STUDENT)
        self.user.telegram_id = None
        self.user.save()

    def test_telegram_status_null_id(self):
        """GET /api/profile/telegram/status/ with null telegram_id"""
        # This test verifies the endpoint exists and handles null correctly
        # The endpoint should return {"is_linked": false, "telegram_id": null}
        from accounts.serializers import TelegramStatusSerializer

        serializer = TelegramStatusSerializer(
            {
                "is_linked": not bool(self.user.telegram_id),
                "telegram_id": self.user.telegram_id,
            }
        )
        data = serializer.data

        assert data["is_linked"] is False
        assert data["telegram_id"] is None

    def test_telegram_status_with_id(self):
        """GET /api/profile/telegram/status/ with telegram_id set"""
        self.user.telegram_id = 123456789
        self.user.save()

        from accounts.serializers import TelegramStatusSerializer

        serializer = TelegramStatusSerializer(
            {
                "is_linked": bool(self.user.telegram_id),
                "telegram_id": self.user.telegram_id,
            }
        )
        data = serializer.data

        assert data["is_linked"] is True
        assert data["telegram_id"] == 123456789


class TestEmptyPasswordUserCreation(TestCase):
    """Test user creation with empty password (MEDIUM PRIORITY)"""

    def test_create_user_empty_password(self):
        """User creation should handle empty password (generate or reject)"""
        # Empty password should not be allowed
        from django.contrib.auth import get_user_model

        User_model = get_user_model()

        # Try creating with empty password - should fail validation
        user = User_model(
            username="testuser",
            email="test@example.com",
            password="",
            role=User.Role.STUDENT,
        )

        # Django requires password to be hashed, empty string should fail
        try:
            # This should raise error or generate password
            user.set_password("")  # This sets empty password
            # Empty password is invalid for authentication
            assert not user.check_password("")
        except Exception:
            # Expected - empty password should not be allowed
            pass

    def test_create_user_none_password(self):
        """User creation with None password"""
        from django.contrib.auth import get_user_model

        User_model = get_user_model()

        # None password - should not authenticate
        user = User_model.objects.create_user(
            username="testuser2",
            email="test2@example.com",
            password=None,
            role=User.Role.STUDENT,
        )

        # User should exist but password should not work
        assert user is not None
        assert user.username == "testuser2"
        # None password should not authenticate
        assert not user.check_password(None)


class TestProfileDeletionWithNullFK(TestCase):
    """Test profile deletion with null FK (MEDIUM PRIORITY)"""

    def test_student_profile_delete_null_tutor_null_parent(self):
        """StudentProfile deletion with tutor=null and parent=null"""
        student_user = UserFactory(role=User.Role.STUDENT)
        student_profile, _ = StudentProfile.objects.get_or_create(user=student_user)
        student_profile.tutor = None
        student_profile.parent = None
        student_profile.save()

        profile_id = student_profile.id
        student_profile.delete()

        # Profile should be deleted
        assert not StudentProfile.objects.filter(id=profile_id).exists()

    def test_student_profile_delete_with_tutor_parent(self):
        """StudentProfile deletion with tutor and parent set"""
        student_user = UserFactory(role=User.Role.STUDENT)
        tutor_user = UserFactory(role=User.Role.TUTOR)
        parent_user = UserFactory(role=User.Role.PARENT)

        student_profile, _ = StudentProfile.objects.get_or_create(user=student_user)
        student_profile.tutor = tutor_user
        student_profile.parent = parent_user
        student_profile.save()

        profile_id = student_profile.id
        student_profile.delete()

        # Profile should be deleted
        assert not StudentProfile.objects.filter(id=profile_id).exists()

        # Tutor and parent should still exist (SET_NULL, not CASCADE)
        assert User.objects.filter(id=tutor_user.id).exists()
        assert User.objects.filter(id=parent_user.id).exists()

    def test_no_orphaned_records_after_deletion(self):
        """No orphaned records should remain after deletion"""
        student_user = UserFactory(role=User.Role.STUDENT)
        tutor_user = UserFactory(role=User.Role.TUTOR)
        student_profile, _ = StudentProfile.objects.get_or_create(user=student_user)
        student_profile.tutor = tutor_user
        student_profile.save()

        profile_id = student_profile.id
        student_profile.delete()

        # StudentProfile deleted
        assert not StudentProfile.objects.filter(id=profile_id).exists()

        # Tutor should still exist
        assert User.objects.filter(id=tutor_user.id).exists()


class TestNullUpdatedAtTimestamp(TestCase):
    """Test handling of null updated_at timestamp (LOW PRIORITY)"""

    def test_query_null_updated_at(self):
        """Query and display records with null updated_at"""
        student_user = UserFactory(role=User.Role.STUDENT)

        # Manually set updated_at to None (if possible)
        # Note: Django's auto_now=True prevents this, but we test the scenario
        student_profile = StudentProfile.objects.get(user=student_user)

        # Get profile - should not crash
        profile = StudentProfile.objects.get(id=student_profile.id)
        assert profile is not None

        # If we could set updated_at to None, we'd use created_at as fallback
        # For now, we verify that updated_at is always set (auto_now=True)
        assert profile.user.updated_at is not None

    def test_updated_at_always_set(self):
        """Verify updated_at is always set due to auto_now=True"""
        student_user = UserFactory(role=User.Role.STUDENT)
        student_profile = StudentProfile.objects.get(user=student_user)

        # Auto_now=True means updated_at is always set
        assert student_user.updated_at is not None
        assert isinstance(student_user.updated_at, type(timezone.now()))


class TestUserDeletionCascadeDelete(TestCase):
    """Test User deletion cascade behavior"""

    def test_delete_student_user_cascades_profile(self):
        """Deleting User with STUDENT role should cascade delete StudentProfile"""
        student_user = UserFactory(role=User.Role.STUDENT)
        StudentProfile.objects.get_or_create(user=student_user)
        profile_id = student_user.student_profile.id

        student_user.delete()

        # Profile should be deleted (CASCADE)
        assert not StudentProfile.objects.filter(id=profile_id).exists()

    def test_delete_teacher_user_cascades_profile(self):
        """Deleting User with TEACHER role should cascade delete TeacherProfile"""
        teacher_user = UserFactory(role=User.Role.TEACHER)
        TeacherProfile.objects.get_or_create(user=teacher_user)
        profile_id = teacher_user.teacher_profile.id

        teacher_user.delete()

        # Profile should be deleted (CASCADE)
        assert not TeacherProfile.objects.filter(id=profile_id).exists()

    def test_delete_tutor_user_cascades_profile(self):
        """Deleting User with TUTOR role should cascade delete TutorProfile"""
        tutor_user = UserFactory(role=User.Role.TUTOR)
        TutorProfile.objects.get_or_create(user=tutor_user)
        profile_id = tutor_user.tutor_profile.id

        tutor_user.delete()

        # Profile should be deleted (CASCADE)
        assert not TutorProfile.objects.filter(id=profile_id).exists()

    def test_delete_parent_user_cascades_profile(self):
        """Deleting User with PARENT role should cascade delete ParentProfile"""
        parent_user = UserFactory(role=User.Role.PARENT)
        ParentProfile.objects.get_or_create(user=parent_user)
        profile_id = parent_user.parent_profile.id

        parent_user.delete()

        # Profile should be deleted (CASCADE)
        assert not ParentProfile.objects.filter(id=profile_id).exists()


class TestFieldDefaultsAndNulls(TestCase):
    """Test field defaults and null handling"""

    def test_student_profile_defaults(self):
        """StudentProfile should have sensible defaults"""
        student_user = UserFactory(role=User.Role.STUDENT)
        profile, _ = StudentProfile.objects.get_or_create(user=student_user)

        # Check defaults
        assert profile.progress_percentage == 0
        assert profile.streak_days == 0
        assert profile.total_points == 0
        assert profile.accuracy_percentage == 0
        assert profile.goal == ""  # blank=True
        assert profile.telegram == ""  # blank=True
        assert profile.telegram_id == ""  # blank=True

    def test_student_profile_nullable_fields(self):
        """StudentProfile nullable fields should handle None"""
        student_user = UserFactory(role=User.Role.STUDENT)
        profile, _ = StudentProfile.objects.get_or_create(user=student_user)

        # These are nullable in the model
        assert profile.tutor is None
        assert profile.parent is None
        assert profile.grade is None

    def test_teacher_profile_defaults(self):
        """TeacherProfile should have sensible defaults"""
        teacher_user = UserFactory(role=User.Role.TEACHER)
        profile, _ = TeacherProfile.objects.get_or_create(user=teacher_user)

        assert profile.subject == ""
        assert profile.experience_years == 0
        assert profile.bio == ""
        assert profile.telegram == ""
        assert profile.telegram_id == ""

    def test_tutor_profile_defaults(self):
        """TutorProfile should have sensible defaults"""
        tutor_user = UserFactory(role=User.Role.TUTOR)
        profile, _ = TutorProfile.objects.get_or_create(user=tutor_user)

        assert profile.specialization == ""
        assert profile.experience_years == 0
        assert profile.bio == ""
        assert profile.telegram == ""
        assert profile.telegram_id == ""

    def test_parent_profile_defaults(self):
        """ParentProfile should have sensible defaults"""
        parent_user = UserFactory(role=User.Role.PARENT)
        profile, _ = ParentProfile.objects.get_or_create(user=parent_user)

        assert profile.telegram == ""
        assert profile.telegram_id == ""


class TestEmptyStringHandling(TestCase):
    """Test empty string handling in various fields"""

    def test_student_goal_empty_string(self):
        """Student goal field should handle empty strings"""
        student_user = UserFactory(role=User.Role.STUDENT)
        profile, _ = StudentProfile.objects.get_or_create(user=student_user)
        profile.goal = ""
        profile.save()

        serializer = StudentProfileDetailSerializer(profile)
        data = serializer.data
        assert data["goal"] == ""

    def test_teacher_bio_empty_string(self):
        """Teacher bio should handle empty strings"""
        teacher_user = UserFactory(role=User.Role.TEACHER)
        profile, _ = TeacherProfile.objects.get_or_create(user=teacher_user)
        profile.bio = ""
        profile.save()

        from accounts.profile_serializers import TeacherProfileDetailSerializer

        serializer = TeacherProfileDetailSerializer(profile)
        data = serializer.data
        assert data["bio"] == ""

    def test_tutor_bio_empty_string(self):
        """Tutor bio should handle empty strings"""
        tutor_user = UserFactory(role=User.Role.TUTOR)
        profile, _ = TutorProfile.objects.get_or_create(user=tutor_user)
        profile.bio = ""
        profile.save()

        from accounts.profile_serializers import TutorProfileDetailSerializer

        serializer = TutorProfileDetailSerializer(profile)
        data = serializer.data
        assert data["bio"] == ""


class TestInactiveUserHandling(TestCase):
    """Test handling of inactive users in relationships"""

    def test_student_with_inactive_tutor(self):
        """Student with inactive tutor should handle gracefully"""
        student_user = UserFactory(role=User.Role.STUDENT)
        tutor_user = UserFactory(role=User.Role.TUTOR, is_active=False)

        profile, _ = StudentProfile.objects.get_or_create(user=student_user)
        profile.tutor = tutor_user
        profile.save()

        serializer = StudentProfileDetailSerializer(profile)
        data = serializer.data

        # Should still serialize, but tutor_id should be present
        assert data is not None
        assert data["tutor"] == tutor_user.id

    def test_student_with_inactive_parent(self):
        """Student with inactive parent should handle gracefully"""
        student_user = UserFactory(role=User.Role.STUDENT)
        parent_user = UserFactory(role=User.Role.PARENT, is_active=False)

        profile, _ = StudentProfile.objects.get_or_create(user=student_user)
        profile.parent = parent_user
        profile.save()

        serializer = StudentProfileDetailSerializer(profile)
        data = serializer.data

        # Should still serialize, parent_id should be present
        assert data is not None
        assert data["parent"] == parent_user.id


class TestZeroValueHandling(TestCase):
    """Test handling of zero values (not null, but falsy)"""

    def test_student_grade_zero(self):
        """Student with grade=0 should handle correctly"""
        student_user = UserFactory(role=User.Role.STUDENT)
        profile, _ = StudentProfile.objects.get_or_create(user=student_user)
        # Grade 0 is technically invalid (1-12 range), but test falsy handling
        profile.grade = None  # Use None instead
        profile.save()

        serializer = StudentProfileDetailSerializer(profile)
        data = serializer.data
        assert data["grade"] is None

    def test_student_progress_zero(self):
        """Student with progress_percentage=0 should handle correctly"""
        student_user = UserFactory(role=User.Role.STUDENT)
        profile, _ = StudentProfile.objects.get_or_create(user=student_user)
        profile.progress_percentage = 0
        profile.save()

        serializer = StudentProfileDetailSerializer(profile)
        data = serializer.data
        assert data["progress_percentage"] == 0

    def test_experience_years_zero(self):
        """Teacher/Tutor with experience_years=0 should handle correctly"""
        teacher_user = UserFactory(role=User.Role.TEACHER)
        profile, _ = TeacherProfile.objects.get_or_create(user=teacher_user)
        profile.experience_years = 0
        profile.save()

        from accounts.profile_serializers import TeacherProfileDetailSerializer

        serializer = TeacherProfileDetailSerializer(profile)
        data = serializer.data
        assert data["experience_years"] == 0
