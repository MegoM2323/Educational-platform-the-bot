"""
Data Corruption Prevention Tests for All 68 Fixes
Tests data integrity, orphaned references, state inconsistencies, and recovery
"""
import pytest
from django.db import transaction, IntegrityError
from django.core.exceptions import ValidationError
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


class TestOrphanedReferences:
    """Test prevention of orphaned foreign key references"""

    def test_parent_deletion_prevents_orphaned_fk(self):
        """Deleting parent should SET_NULL on StudentProfile.parent"""
        parent = ParentFactory()
        student = StudentFactory()
        profile = StudentProfileFactory(user=student, parent=parent)
        parent_id = parent.id

        parent.delete()
        profile.refresh_from_db()

        assert profile.parent is None
        assert not User.objects.filter(id=parent_id).exists()

    def test_tutor_deletion_prevents_orphaned_fk(self):
        """Deleting tutor should SET_NULL on StudentProfile.tutor"""
        tutor = TutorFactory()
        student = StudentFactory()
        profile = StudentProfileFactory(user=student, tutor=tutor)
        tutor_id = tutor.id

        tutor.delete()
        profile.refresh_from_db()

        assert profile.tutor is None
        assert not User.objects.filter(id=tutor_id).exists()

    def test_student_deletion_cleans_related_data(self):
        """Deleting student should cascade correctly"""
        student = StudentFactory()
        profile = StudentProfileFactory(user=student)
        student_id = student.id

        student.delete()

        assert not StudentProfile.objects.filter(user__id=student_id).exists()
        assert not User.objects.filter(id=student_id).exists()

    def test_multiple_students_orphaned_prevention(self):
        """Multiple students with same parent, parent deletion"""
        parent = ParentFactory()
        students = [StudentFactory() for _ in range(3)]
        profiles = [StudentProfileFactory(user=s, parent=parent) for s in students]

        parent.delete()

        for profile in profiles:
            profile.refresh_from_db()
            assert profile.parent is None


class TestDataConsistency:
    """Test data consistency across operations"""

    def test_user_profile_consistency_on_save(self):
        """User and profile should remain consistent on save"""
        student = StudentFactory()
        profile = StudentProfileFactory(user=student)

        student.first_name = "Updated"
        student.save()

        profile.refresh_from_db()
        assert profile.user.first_name == "Updated"

    def test_role_change_consistency(self):
        """Role change should not leave orphaned data"""
        user = StudentFactory()
        student_profile = StudentProfileFactory(user=user)

        user.role = User.Role.TEACHER
        user.save()

        user.refresh_from_db()
        student_profile.refresh_from_db()
        assert user.role == User.Role.TEACHER
        assert student_profile.user.role == User.Role.TEACHER

    def test_field_update_consistency(self):
        """Field updates should not corrupt related data"""
        teacher = TeacherFactory()
        profile = TeacherProfileFactory(user=teacher, bio="original")

        teacher.first_name = "Updated"
        teacher.save()
        profile.bio = "updated bio"
        profile.save()

        teacher.refresh_from_db()
        profile.refresh_from_db()
        assert teacher.first_name == "Updated"
        assert profile.bio == "updated bio"


class TestDuplicatePrevention:
    """Test prevention of duplicate data"""

    def test_unique_email_prevents_duplicates(self):
        """Email uniqueness should prevent duplicates"""
        user1 = UserFactory(email="test@example.com")
        with pytest.raises(IntegrityError):
            UserFactory(email="test@example.com")

    def test_unique_username_prevents_duplicates(self):
        """Username uniqueness should prevent duplicates"""
        user1 = UserFactory(username="testuser")
        with pytest.raises(IntegrityError):
            UserFactory(username="testuser")

    def test_unique_telegram_id_prevents_duplicates(self):
        """telegram_id uniqueness should prevent duplicates"""
        user1 = UserFactory(telegram_id=12345)
        with pytest.raises(IntegrityError):
            UserFactory(telegram_id=12345)

    def test_multiple_profiles_same_user_allowed(self):
        """Same user can have multiple profile types"""
        user = UserFactory()
        student_prof = StudentProfileFactory(user=user)
        teacher_prof = TeacherProfileFactory(user=user)

        assert StudentProfile.objects.filter(user=user).exists()
        assert TeacherProfile.objects.filter(user=user).exists()


class TestValidationEnforcement:
    """Test that validations are properly enforced"""

    def test_tutor_role_validation_enforced(self):
        """created_by_tutor must have TUTOR role"""
        non_tutor = StudentFactory()
        user = UserFactory.build(created_by_tutor=non_tutor)

        with pytest.raises(ValidationError):
            user.full_clean()

    def test_active_tutor_validation_enforced(self):
        """created_by_tutor must be active"""
        tutor = TutorFactory(is_active=False)
        user = UserFactory.build(created_by_tutor=tutor)

        with pytest.raises(ValidationError):
            user.full_clean()

    def test_self_reference_validation_enforced(self):
        """User cannot be created by themselves"""
        user = UserFactory(role=User.Role.TUTOR)
        user.created_by_tutor = user

        with pytest.raises(ValidationError):
            user.full_clean()

    def test_student_profile_tutor_role_validation(self):
        """StudentProfile.tutor must have TUTOR role"""
        non_tutor = StudentFactory()
        student = StudentFactory()
        profile = StudentProfileFactory.build(user=student, tutor=non_tutor)

        with pytest.raises(ValidationError):
            profile.full_clean()

    def test_student_profile_parent_role_validation(self):
        """StudentProfile.parent must have PARENT role"""
        non_parent = StudentFactory()
        student = StudentFactory()
        profile = StudentProfileFactory.build(user=student, parent=non_parent)

        with pytest.raises(ValidationError):
            profile.full_clean()

    def test_grade_boundary_validation_enforced(self):
        """Grade must be between 1 and 12"""
        student = StudentFactory()

        # Test below minimum
        profile = StudentProfileFactory.build(user=student, grade=0)
        with pytest.raises(ValidationError):
            profile.full_clean()

        # Test above maximum
        profile = StudentProfileFactory.build(user=student, grade=13)
        with pytest.raises(ValidationError):
            profile.full_clean()


class TestNullFieldHandling:
    """Test proper handling of nullable fields"""

    def test_null_tutor_valid(self):
        """StudentProfile with null tutor is valid"""
        student = StudentFactory()
        profile = StudentProfileFactory(user=student, tutor=None)
        profile.full_clean()
        assert profile.tutor is None

    def test_null_parent_valid(self):
        """StudentProfile with null parent is valid"""
        student = StudentFactory()
        profile = StudentProfileFactory(user=student, parent=None)
        profile.full_clean()
        assert profile.parent is None

    def test_null_avatar_valid(self):
        """User with null avatar is valid"""
        user = UserFactory(avatar=None)
        user.full_clean()
        assert user.avatar is None

    def test_null_telegram_id_valid(self):
        """User with null telegram_id is valid"""
        user = UserFactory(telegram_id=None)
        user.full_clean()
        assert user.telegram_id is None

    def test_null_created_by_tutor_valid(self):
        """User with null created_by_tutor is valid"""
        user = UserFactory(created_by_tutor=None)
        user.full_clean()
        assert user.created_by_tutor is None


class TestPasswordIntegrity:
    """Test password field integrity"""

    def test_active_user_password_required(self):
        """Active user must have password"""
        user = UserFactory.build(is_active=True, password="")
        with pytest.raises(ValidationError):
            user.full_clean()

    def test_active_user_password_validation_persists(self):
        """Password requirement persists across operations"""
        user = UserFactory(is_active=True, password="pass123")
        user.password = ""
        with pytest.raises(ValidationError):
            user.full_clean()

    def test_inactive_user_no_password_allowed(self):
        """Inactive user can have no password"""
        user = UserFactory.build(is_active=False, password="")
        user.full_clean()  # Should not raise

    def test_password_change_maintains_integrity(self):
        """Password changes should maintain integrity"""
        user = UserFactory(is_active=True, password="oldpass")
        user.password = "newpass"
        user.save()
        user.refresh_from_db()
        assert user.password == "newpass"


class TestAvatarIntegrity:
    """Test avatar field integrity"""

    def test_avatar_size_limit_enforced(self):
        """Avatar size limit of 10MB enforced"""
        from io import BytesIO
        from PIL import Image
        from django.core.files.uploadedfile import SimpleUploadedFile

        user = UserFactory.build()
        img = Image.new('RGB', (100, 100), color='red')
        img_io = BytesIO()
        img.save(img_io, 'JPEG')
        # Pad to exceed 10MB
        while img_io.getbuffer().nbytes < (10 * 1024 * 1024) + 1:
            img_io.write(b'\x00' * 1024)
        img_io.seek(0)
        user.avatar = SimpleUploadedFile(
            "test.jpg",
            img_io.read(),
            content_type="image/jpeg"
        )
        with pytest.raises(ValidationError):
            user.full_clean()

    def test_avatar_none_always_valid(self):
        """No avatar is always valid"""
        user = UserFactory(avatar=None)
        user.full_clean()  # Should not raise


class TestFieldTypeIntegrity:
    """Test field type integrity"""

    def test_boolean_fields_type_enforced(self):
        """Boolean fields should maintain type"""
        user = UserFactory(is_active=True)
        assert isinstance(user.is_active, bool)

        user.is_active = False
        user.save()
        user.refresh_from_db()
        assert isinstance(user.is_active, bool)

    def test_integer_fields_type_enforced(self):
        """Integer fields should maintain type"""
        student = StudentFactory()
        profile = StudentProfileFactory(user=student, grade=6)
        assert isinstance(profile.grade, int)

    def test_datetime_fields_type_enforced(self):
        """DateTime fields should maintain type"""
        user = UserFactory()
        assert user.created_at is not None
        assert hasattr(user.created_at, 'year')


class TestCascadeIntegrity:
    """Test cascade operations maintain integrity"""

    def test_parent_profile_cascade_delete(self):
        """Parent deletion cascades to ParentProfile"""
        parent = ParentFactory()
        profile = ParentProfileFactory(user=parent)
        parent_id = parent.id

        parent.delete()

        assert ParentProfile.objects.filter(user__id=parent_id).count() == 0

    def test_tutor_profile_cascade_delete(self):
        """Tutor deletion cascades to TutorProfile"""
        tutor = TutorFactory()
        profile = TutorProfileFactory(user=tutor)
        tutor_id = tutor.id

        tutor.delete()

        assert TutorProfile.objects.filter(user__id=tutor_id).count() == 0

    def test_student_profile_cascade_delete(self):
        """Student deletion cascades to StudentProfile"""
        student = StudentFactory()
        profile = StudentProfileFactory(user=student)
        student_id = student.id

        student.delete()

        assert StudentProfile.objects.filter(user__id=student_id).count() == 0


class TestTransactionRollback:
    """Test transaction rollback prevents corruption"""

    def test_validation_error_prevents_save(self):
        """ValidationError should prevent save"""
        user = UserFactory.build(is_active=True, password="")

        with pytest.raises(ValidationError):
            user.full_clean()

        # User should not be in database
        assert User.objects.filter(username=user.username).count() == 0

    def test_integrity_error_prevents_duplicate(self):
        """IntegrityError should prevent duplicate"""
        user1 = UserFactory(email="test@example.com")

        with pytest.raises(IntegrityError):
            UserFactory(email="test@example.com")

        # Only one user should exist
        assert User.objects.filter(email="test@example.com").count() == 1


class TestStateConsistency:
    """Test state consistency across operations"""

    def test_role_consistent_after_change(self):
        """User role should be consistent after change"""
        user = StudentFactory()
        original_role = user.role

        user.role = User.Role.TEACHER
        user.save()

        user.refresh_from_db()
        assert user.role == User.Role.TEACHER
        assert user.role != original_role

    def test_active_status_consistent_after_change(self):
        """User active status should be consistent"""
        user = UserFactory(is_active=True)
        user.is_active = False
        user.save()

        user.refresh_from_db()
        assert user.is_active is False

    def test_profile_data_consistent_after_update(self):
        """Profile data should be consistent after update"""
        student = StudentFactory()
        profile = StudentProfileFactory(user=student, grade=6)

        profile.grade = 9
        profile.save()

        profile.refresh_from_db()
        assert profile.grade == 9


class TestQueryConsistency:
    """Test query results consistency"""

    def test_filter_results_consistent(self):
        """Filter results should be consistent"""
        parent = ParentFactory()
        students = [StudentFactory() for _ in range(3)]
        profiles = [StudentProfileFactory(user=s, parent=parent) for s in students]

        result_set = StudentProfile.objects.filter(parent=parent)
        assert result_set.count() == 3

        # Query again, should still be 3
        assert StudentProfile.objects.filter(parent=parent).count() == 3

    def test_count_consistent_with_iteration(self):
        """Count should match iteration"""
        parent = ParentFactory()
        students = [StudentFactory() for _ in range(5)]
        profiles = [StudentProfileFactory(user=s, parent=parent) for s in students]

        count = StudentProfile.objects.filter(parent=parent).count()
        list_count = len(list(StudentProfile.objects.filter(parent=parent)))

        assert count == list_count == 5


class TestRecoveryAfterCorruption:
    """Test recovery mechanisms if corruption occurs"""

    def test_can_reassign_null_parent(self):
        """Can reassign parent after it's set to null"""
        parent1 = ParentFactory()
        parent2 = ParentFactory()
        student = StudentFactory()
        profile = StudentProfileFactory(user=student, parent=parent1)

        parent1.delete()
        profile.refresh_from_db()
        assert profile.parent is None

        # Should be able to assign new parent
        profile.parent = parent2
        profile.save()
        assert profile.parent.id == parent2.id

    def test_can_reassign_null_tutor(self):
        """Can reassign tutor after it's set to null"""
        tutor1 = TutorFactory()
        tutor2 = TutorFactory()
        student = StudentFactory()
        profile = StudentProfileFactory(user=student, tutor=tutor1)

        tutor1.delete()
        profile.refresh_from_db()
        assert profile.tutor is None

        # Should be able to assign new tutor
        profile.tutor = tutor2
        profile.save()
        assert profile.tutor.id == tutor2.id
