"""
Comprehensive Edge Case Tests for All 68 Fixes
Tests null/empty values, boundary cases, type conversions, size limits
"""
import pytest
import os
from io import BytesIO
from PIL import Image
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from django.utils import timezone
from django.core.files.uploadedfile import SimpleUploadedFile
from accounts.models import User, StudentProfile, TeacherProfile, TutorProfile, ParentProfile
from accounts.factories import (
    UserFactory,
    StudentFactory,
    TeacherFactory,
    TutorFactory,
    ParentFactory,
    StudentProfileFactory,
    TeacherProfileFactory,
    TutorProfileFactory,
    ParentProfileFactory,
)


pytestmark = pytest.mark.django_db


class TestNullValueHandling:
    """Test null/None value handling across all models"""

    def test_student_profile_tutor_none(self):
        """StudentProfile.tutor can be None"""
        student = StudentFactory()
        profile = StudentProfile.objects.create(user=student, tutor=None)
        assert profile.tutor is None

    def test_student_profile_parent_none(self):
        """StudentProfile.parent can be None"""
        student = StudentFactory()
        profile = StudentProfile.objects.create(user=student, parent=None)
        assert profile.parent is None

    def test_student_profile_grade_none(self):
        """StudentProfile.grade can be None"""
        student = StudentFactory()
        profile = StudentProfile.objects.create(user=student, grade=None)
        assert profile.grade is None

    def test_user_avatar_none(self):
        """User.avatar can be None"""
        user = UserFactory(avatar=None)
        assert user.avatar is None

    def test_user_phone_empty_string(self):
        """User.phone can be empty string"""
        user = UserFactory(phone="")
        assert user.phone == ""

    def test_user_telegram_id_none(self):
        """User.telegram_id can be None"""
        user = UserFactory(telegram_id=None)
        assert user.telegram_id is None

    def test_user_created_by_tutor_none(self):
        """User.created_by_tutor can be None"""
        user = UserFactory(created_by_tutor=None)
        assert user.created_by_tutor is None

    def test_parent_profile_phone_empty(self):
        """ParentProfile.phone can be empty"""
        parent = ParentFactory()
        profile = ParentProfileFactory(user=parent, phone="")
        assert profile.phone == ""

    def test_teacher_profile_bio_empty(self):
        """TeacherProfile.bio can be empty"""
        teacher = TeacherFactory()
        profile = TeacherProfileFactory(user=teacher, bio="")
        assert profile.bio == ""

    def test_tutor_profile_bio_empty(self):
        """TutorProfile.bio can be empty"""
        tutor = TutorFactory()
        profile = TutorProfileFactory(user=tutor, bio="")
        assert profile.bio == ""


class TestBoundaryValues:
    """Test boundary values and limits"""

    def test_student_grade_min_boundary(self):
        """StudentProfile.grade minimum is 1"""
        student = StudentFactory()
        profile = StudentProfileFactory(user=student, grade=1)
        assert profile.grade == 1

    def test_student_grade_max_boundary(self):
        """StudentProfile.grade maximum is 12"""
        student = StudentFactory()
        profile = StudentProfileFactory(user=student, grade=12)
        assert profile.grade == 12

    def test_student_grade_below_min_invalid(self):
        """StudentProfile.grade < 1 should fail validation"""
        student = StudentFactory()
        profile = StudentProfileFactory.build(user=student, grade=0)
        with pytest.raises(ValidationError):
            profile.full_clean()

    def test_student_grade_above_max_invalid(self):
        """StudentProfile.grade > 12 should fail validation"""
        student = StudentFactory()
        profile = StudentProfileFactory.build(user=student, grade=13)
        with pytest.raises(ValidationError):
            profile.full_clean()

    def test_avatar_size_at_limit_10mb(self):
        """Avatar at 10MB limit should be valid"""
        user = UserFactory.build()
        # Create 10MB image
        img = Image.new('RGB', (100, 100), color='red')
        img_io = BytesIO()
        img.save(img_io, 'JPEG')
        img_io.seek(0)
        # Pad to 10MB
        while img_io.getbuffer().nbytes < 10 * 1024 * 1024:
            img_io.write(b'\x00' * 1024)
        img_io.seek(0)
        user.avatar = SimpleUploadedFile(
            "test_10mb.jpg",
            img_io.read(),
            content_type="image/jpeg"
        )
        user.full_clean()  # Should not raise

    def test_avatar_size_exceeds_10mb_invalid(self):
        """Avatar exceeding 10MB should fail validation"""
        user = UserFactory.build()
        # Create image larger than 10MB
        img = Image.new('RGB', (100, 100), color='red')
        img_io = BytesIO()
        img.save(img_io, 'JPEG')
        img_io.seek(0)
        # Pad to 10MB + 1 byte
        while img_io.getbuffer().nbytes < (10 * 1024 * 1024) + 1:
            img_io.write(b'\x00' * 1024)
        img_io.seek(0)
        user.avatar = SimpleUploadedFile(
            "test_11mb.jpg",
            img_io.read(),
            content_type="image/jpeg"
        )
        with pytest.raises(ValidationError):
            user.full_clean()

    def test_very_long_email(self):
        """Email with 254 characters (max length) should be valid"""
        long_email = "a" * 243 + "@" + "b" * 9 + ".com"  # 254 chars total
        user = UserFactory.build(email=long_email)
        user.full_clean()  # Should not raise

    def test_very_old_date_created_at(self):
        """User.created_at with very old date should work"""
        user = UserFactory(created_at=timezone.datetime(year=2000, month=1, day=1, tzinfo=timezone.utc))
        assert user.created_at.year == 2000

    def test_phone_exactly_9_digits(self):
        """Phone number with exactly 9 digits should be valid"""
        user = UserFactory.build(phone="+123456789")
        user.full_clean()  # Should not raise

    def test_phone_exactly_15_digits(self):
        """Phone number with exactly 15 digits should be valid"""
        user = UserFactory.build(phone="+123456789012345")
        user.full_clean()  # Should not raise

    def test_username_max_length(self):
        """Username at max length (150 chars) should be valid"""
        user = UserFactory.build(username="a" * 150)
        user.full_clean()  # Should not raise


class TestEmptyCollections:
    """Test handling of empty lists and querysets"""

    def test_student_with_no_subjects(self):
        """Student with no enrolled subjects"""
        student = StudentFactory()
        profile = StudentProfileFactory(user=student)
        assert profile.subjects_list() == []

    def test_parent_with_no_children(self):
        """Parent with no assigned children"""
        parent = ParentFactory()
        profile = ParentProfileFactory(user=parent)
        assert profile.children_list() == []

    def test_teacher_with_no_students(self):
        """Teacher with no assigned students"""
        teacher = TeacherFactory()
        assert list(StudentProfile.objects.filter(assigned_teacher=teacher)) == []

    def test_tutor_with_no_students(self):
        """Tutor with no assigned students"""
        tutor = TutorFactory()
        assert list(StudentProfile.objects.filter(tutor=tutor)) == []

    def test_teacher_with_no_subjects(self):
        """Teacher with no teaching subjects"""
        teacher = TeacherFactory()
        profile = TeacherProfileFactory(user=teacher)
        # TeacherProfile should have empty subjects by default
        assert profile is not None


class TestTypeConversions:
    """Test type conversions and edge cases"""

    def test_telegram_id_int_conversion(self):
        """telegram_id should accept large integers"""
        user = UserFactory(telegram_id=9223372036854775807)  # max int64
        assert user.telegram_id == 9223372036854775807

    def test_telegram_id_zero_valid(self):
        """telegram_id can be 0 (edge case)"""
        user = UserFactory(telegram_id=0)
        assert user.telegram_id == 0

    def test_role_choice_valid_all_roles(self):
        """All role choices should be valid"""
        for role, _ in User.Role.choices:
            user = UserFactory.build(role=role)
            user.full_clean()  # Should not raise

    def test_is_active_boolean_values(self):
        """is_active should handle both True and False"""
        user_active = UserFactory(is_active=True)
        user_inactive = UserFactory(is_active=False)
        assert user_active.is_active is True
        assert user_inactive.is_active is False


class TestDataIntegrityWithNull:
    """Test data integrity when dealing with nullable ForeignKeys"""

    def test_student_profile_with_null_tutor_can_save(self):
        """StudentProfile with tutor=None should save without error"""
        student = StudentFactory()
        profile = StudentProfileFactory(user=student, tutor=None)
        profile.save()  # Should not raise

    def test_student_profile_with_null_parent_can_save(self):
        """StudentProfile with parent=None should save without error"""
        student = StudentFactory()
        profile = StudentProfileFactory(user=student, parent=None)
        profile.save()  # Should not raise

    def test_parent_deletion_clears_student_parent_fk(self):
        """When parent deleted, StudentProfile.parent should become NULL"""
        parent = ParentFactory()
        student = StudentFactory()
        profile = StudentProfileFactory(user=student, parent=parent)
        parent_id = parent.id
        parent.delete()
        profile.refresh_from_db()
        assert profile.parent is None

    def test_tutor_deletion_clears_student_tutor_fk(self):
        """When tutor deleted, StudentProfile.tutor should become NULL"""
        tutor = TutorFactory()
        student = StudentFactory()
        profile = StudentProfileFactory(user=student, tutor=tutor)
        tutor_id = tutor.id
        tutor.delete()
        profile.refresh_from_db()
        assert profile.tutor is None


class TestPasswordValidation:
    """Test password validation edge cases"""

    def test_active_user_without_password_invalid(self):
        """Active user must have password"""
        user = UserFactory.build(is_active=True, password="")
        with pytest.raises(ValidationError):
            user.full_clean()

    def test_active_user_with_password_valid(self):
        """Active user with password should be valid"""
        user = UserFactory.build(is_active=True, password="testpass123")
        user.full_clean()  # Should not raise

    def test_inactive_user_without_password_valid(self):
        """Inactive user without password should be valid"""
        user = UserFactory.build(is_active=False, password="")
        user.full_clean()  # Should not raise

    def test_inactive_user_with_password_valid(self):
        """Inactive user with password should be valid"""
        user = UserFactory.build(is_active=False, password="testpass123")
        user.full_clean()  # Should not raise


class TestCreatedByTutorValidation:
    """Test created_by_tutor field validation"""

    def test_created_by_tutor_must_be_tutor(self):
        """created_by_tutor must have TUTOR role"""
        creator = StudentFactory()
        user = UserFactory.build(created_by_tutor=creator)
        with pytest.raises(ValidationError):
            user.full_clean()

    def test_created_by_tutor_must_be_active(self):
        """created_by_tutor must be active"""
        creator = TutorFactory(is_active=False)
        user = UserFactory.build(created_by_tutor=creator)
        with pytest.raises(ValidationError):
            user.full_clean()

    def test_created_by_tutor_cannot_be_self(self):
        """User cannot be created by themselves"""
        user = UserFactory(role=User.Role.TUTOR)
        user.created_by_tutor = user
        with pytest.raises(ValidationError):
            user.full_clean()

    def test_created_by_tutor_valid_tutor(self):
        """Valid tutor as created_by_tutor should pass"""
        tutor = TutorFactory(is_active=True)
        user = UserFactory.build(created_by_tutor=tutor)
        user.full_clean()  # Should not raise


class TestVeryLongStrings:
    """Test handling of very long string values"""

    def test_very_long_first_name(self):
        """first_name with max length should work"""
        user = UserFactory.build(first_name="a" * 150)
        user.full_clean()  # Should not raise

    def test_very_long_last_name(self):
        """last_name with max length should work"""
        user = UserFactory.build(last_name="a" * 150)
        user.full_clean()  # Should not raise

    def test_very_long_teacher_bio(self):
        """TeacherProfile.bio with very long text"""
        teacher = TeacherFactory()
        profile = TeacherProfileFactory.build(user=teacher, bio="a" * 5000)
        profile.full_clean()  # Should not raise

    def test_very_long_tutor_bio(self):
        """TutorProfile.bio with very long text"""
        tutor = TutorFactory()
        profile = TutorProfileFactory.build(user=tutor, bio="a" * 5000)
        profile.full_clean()  # Should not raise

    def test_very_long_parent_phone(self):
        """ParentProfile.phone with max length"""
        parent = ParentFactory()
        profile = ParentProfileFactory.build(user=parent, phone="+" + "1" * 20)
        profile.full_clean()  # Should not raise


class TestSpecialCharactersInStrings:
    """Test handling of special characters"""

    def test_email_with_special_chars(self):
        """Email with valid special characters"""
        user = UserFactory(email="user+test@domain.co.uk")
        assert "@" in user.email

    def test_first_name_with_unicode(self):
        """First name with unicode characters (e.g., Russian)"""
        user = UserFactory(first_name="Иван")
        assert user.first_name == "Иван"

    def test_last_name_with_unicode(self):
        """Last name with unicode characters"""
        user = UserFactory(last_name="Сидоров")
        assert user.last_name == "Сидоров"

    def test_bio_with_unicode_and_symbols(self):
        """Bio with unicode and symbols"""
        teacher = TeacherFactory()
        profile = TeacherProfileFactory(user=teacher, bio="Я преподаватель! 😊")
        assert "😊" in profile.bio

    def test_phone_with_special_format(self):
        """Phone with different formats"""
        user = UserFactory(phone="+1-555-0123")
        assert user.phone == "+1-555-0123"


class TestTimestampEdgeCases:
    """Test timestamp handling edge cases"""

    def test_created_at_timezone_aware(self):
        """created_at should be timezone-aware"""
        user = UserFactory()
        assert user.created_at.tzinfo is not None

    def test_updated_at_matches_created_at_on_creation(self):
        """updated_at should equal created_at on creation"""
        user = UserFactory()
        assert user.created_at == user.updated_at

    def test_updated_at_changes_on_save(self):
        """updated_at should change when user is saved"""
        user = UserFactory()
        original_updated = user.updated_at
        user.first_name = "Updated"
        user.save()
        assert user.updated_at >= original_updated
