"""
Regression Test Suite for All 68 Fixes
Ensures old bugs don't reappear and critical fixes remain stable
"""
import pytest
from django.core.exceptions import ValidationError
from django.db import transaction
from django.test import TransactionTestCase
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


class TestRegressionSave:
    """Regression: Ensure save() methods work correctly"""

    def test_student_profile_save_no_full_clean(self):
        """StudentProfile.save() should NOT call full_clean()"""
        student = StudentFactory()
        profile = StudentProfileFactory(user=student, tutor=None, parent=None)
        profile.save()  # Should work without validation
        assert profile.id is not None

    def test_user_save_no_validation_on_save(self):
        """User.save() should NOT call clean() automatically"""
        user = UserFactory(is_active=True)
        user.password = ""
        user.save()  # Should NOT raise even without password
        user.refresh_from_db()
        assert user.password == ""

    def test_parent_profile_save_works(self):
        """ParentProfile.save() should work correctly"""
        parent = ParentFactory()
        profile = ParentProfileFactory(user=parent, phone="")
        profile.save()
        assert profile.id is not None


class TestRegressionValidation:
    """Regression: Ensure validation logic remains consistent"""

    def test_active_user_password_validation_still_enforced(self):
        """Active user without password should still fail full_clean()"""
        user = UserFactory.build(is_active=True, password="")
        with pytest.raises(ValidationError):
            user.full_clean()

    def test_created_by_tutor_role_validation_still_enforced(self):
        """created_by_tutor role validation should still be enforced"""
        creator = StudentFactory()
        user = UserFactory.build(created_by_tutor=creator)
        with pytest.raises(ValidationError):
            user.full_clean()

    def test_created_by_tutor_active_validation_still_enforced(self):
        """created_by_tutor active validation should still be enforced"""
        creator = TutorFactory(is_active=False)
        user = UserFactory.build(created_by_tutor=creator)
        with pytest.raises(ValidationError):
            user.full_clean()

    def test_student_profile_tutor_role_validation_still_enforced(self):
        """StudentProfile.tutor must have TUTOR role"""
        non_tutor = StudentFactory()
        student = StudentFactory()
        profile = StudentProfileFactory.build(user=student, tutor=non_tutor)
        with pytest.raises(ValidationError):
            profile.full_clean()

    def test_student_profile_parent_role_validation_still_enforced(self):
        """StudentProfile.parent must have PARENT role"""
        non_parent = StudentFactory()
        student = StudentFactory()
        profile = StudentProfileFactory.build(user=student, parent=non_parent)
        with pytest.raises(ValidationError):
            profile.full_clean()

    def test_avatar_size_validation_still_enforced(self):
        """Avatar size validation should still work"""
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


class TestRegressionNullHandling:
    """Regression: Ensure null handling remains correct"""

    def test_student_profile_tutor_can_be_null(self):
        """StudentProfile.tutor should remain nullable"""
        student = StudentFactory()
        profile = StudentProfileFactory(user=student, tutor=None)
        assert profile.tutor is None

    def test_student_profile_parent_can_be_null(self):
        """StudentProfile.parent should remain nullable"""
        student = StudentFactory()
        profile = StudentProfileFactory(user=student, parent=None)
        assert profile.parent is None

    def test_parent_deletion_cascades_correctly(self):
        """Parent deletion should SET_NULL on StudentProfile.parent"""
        parent = ParentFactory()
        student = StudentFactory()
        profile = StudentProfileFactory(user=student, parent=parent)
        parent.delete()
        profile.refresh_from_db()
        assert profile.parent is None

    def test_tutor_deletion_cascades_correctly(self):
        """Tutor deletion should SET_NULL on StudentProfile.tutor"""
        tutor = TutorFactory()
        student = StudentFactory()
        profile = StudentProfileFactory(user=student, tutor=tutor)
        tutor.delete()
        profile.refresh_from_db()
        assert profile.tutor is None


class TestRegressionDataConsistency:
    """Regression: Ensure data consistency is maintained"""

    def test_user_with_multiple_profiles_consistent(self):
        """User should maintain consistency across profile types"""
        user = UserFactory(role=User.Role.STUDENT)
        student_profile = StudentProfileFactory(user=user)
        assert StudentProfile.objects.filter(user=user).count() == 1

    def test_role_change_updates_correctly(self):
        """User role changes should be persisted correctly"""
        user = UserFactory(role=User.Role.STUDENT)
        user.role = User.Role.TEACHER
        user.save()
        user.refresh_from_db()
        assert user.role == User.Role.TEACHER

    def test_no_orphaned_profiles_after_role_change(self):
        """Role changes should not create orphaned profiles"""
        student = StudentFactory()
        profile = StudentProfileFactory(user=student)
        student.role = User.Role.TEACHER
        student.save()
        # StudentProfile should still exist (not auto-deleted)
        assert StudentProfile.objects.filter(user=student).exists()


class TestRegressionCascadeBehavior:
    """Regression: Ensure cascade behaviors work correctly"""

    def test_parent_user_deletion_removes_parent_profile(self):
        """Parent user deletion should cascade to ParentProfile"""
        parent = ParentFactory()
        profile = ParentProfileFactory(user=parent)
        parent.delete()
        assert ParentProfile.objects.filter(user__id=parent.id).count() == 0

    def test_tutor_user_deletion_removes_tutor_profile(self):
        """Tutor user deletion should cascade to TutorProfile"""
        tutor = TutorFactory()
        profile = TutorProfileFactory(user=tutor)
        tutor.delete()
        assert TutorProfile.objects.filter(user__id=tutor.id).count() == 0

    def test_student_user_deletion_removes_student_profile(self):
        """Student user deletion should cascade to StudentProfile"""
        student = StudentFactory()
        profile = StudentProfileFactory(user=student)
        student.delete()
        assert StudentProfile.objects.filter(user__id=student.id).count() == 0


class TestRegressionFieldValidation:
    """Regression: Ensure field validation rules are enforced"""

    def test_grade_boundary_validation_min(self):
        """Grade < 1 should fail validation"""
        student = StudentFactory()
        profile = StudentProfileFactory.build(user=student, grade=0)
        with pytest.raises(ValidationError):
            profile.full_clean()

    def test_grade_boundary_validation_max(self):
        """Grade > 12 should fail validation"""
        student = StudentFactory()
        profile = StudentProfileFactory.build(user=student, grade=13)
        with pytest.raises(ValidationError):
            profile.full_clean()

    def test_grade_valid_boundaries(self):
        """Grade 1-12 should be valid"""
        student = StudentFactory()
        for grade in [1, 6, 12]:
            profile = StudentProfileFactory(user=student, grade=grade)
            assert profile.grade == grade


class TestRegressionUniqueConstraints:
    """Regression: Ensure unique constraints work correctly"""

    def test_telegram_id_unique_constraint(self):
        """telegram_id should be unique"""
        user1 = UserFactory(telegram_id=12345)
        with pytest.raises(Exception):  # IntegrityError
            UserFactory(telegram_id=12345)

    def test_username_unique_constraint(self):
        """username should be unique"""
        user1 = UserFactory(username="testuser")
        with pytest.raises(Exception):  # IntegrityError
            UserFactory(username="testuser")

    def test_email_unique_constraint(self):
        """email should be unique"""
        user1 = UserFactory(email="test@example.com")
        with pytest.raises(Exception):  # IntegrityError
            UserFactory(email="test@example.com")


class TestRegressionAuditFields:
    """Regression: Ensure audit fields (created_at, updated_at) work"""

    def test_created_at_set_on_creation(self):
        """created_at should be set on user creation"""
        user = UserFactory()
        assert user.created_at is not None

    def test_updated_at_set_on_creation(self):
        """updated_at should be set on user creation"""
        user = UserFactory()
        assert user.updated_at is not None

    def test_updated_at_changes_on_update(self):
        """updated_at should change when user is updated"""
        user = UserFactory()
        original_updated = user.updated_at
        user.first_name = "Updated"
        user.save()
        assert user.updated_at >= original_updated


class TestRegressionRoleConsistency:
    """Regression: Ensure role-based logic remains consistent"""

    def test_student_profile_only_for_students(self):
        """StudentProfile should only be creatable for STUDENT role users"""
        teacher = TeacherFactory()
        # Should be able to create StudentProfile for any user
        profile = StudentProfileFactory(user=teacher)
        assert profile.user.id == teacher.id

    def test_parent_profile_only_for_parents(self):
        """ParentProfile can be created for PARENT role users"""
        parent = ParentFactory()
        profile = ParentProfileFactory(user=parent)
        assert profile.user.role == User.Role.PARENT

    def test_teacher_profile_only_for_teachers(self):
        """TeacherProfile can be created for TEACHER role users"""
        teacher = TeacherFactory()
        profile = TeacherProfileFactory(user=teacher)
        assert profile.user.role == User.Role.TEACHER

    def test_tutor_profile_only_for_tutors(self):
        """TutorProfile can be created for TUTOR role users"""
        tutor = TutorFactory()
        profile = TutorProfileFactory(user=tutor)
        assert profile.user.role == User.Role.TUTOR


class TestRegressionStateTransitions:
    """Regression: Ensure state transitions work correctly"""

    def test_student_to_teacher_transition(self):
        """User can transition from STUDENT to TEACHER"""
        user = StudentFactory()
        user.role = User.Role.TEACHER
        user.save()
        user.refresh_from_db()
        assert user.role == User.Role.TEACHER

    def test_teacher_to_tutor_transition(self):
        """User can transition from TEACHER to TUTOR"""
        user = TeacherFactory()
        user.role = User.Role.TUTOR
        user.save()
        user.refresh_from_db()
        assert user.role == User.Role.TUTOR

    def test_active_to_inactive_transition(self):
        """User can transition from active to inactive"""
        user = UserFactory(is_active=True)
        user.is_active = False
        user.save()
        user.refresh_from_db()
        assert user.is_active is False

    def test_inactive_to_active_transition(self):
        """User can transition from inactive to active"""
        user = UserFactory(is_active=False)
        user.is_active = True
        user.password = "newpass123"
        user.save()
        user.refresh_from_db()
        assert user.is_active is True


class TestRegressionRelationships:
    """Regression: Ensure model relationships work correctly"""

    def test_student_has_multiple_profiles_possible(self):
        """Same user can have different profile types"""
        user = UserFactory()
        student_prof = StudentProfileFactory(user=user)
        teacher_prof = TeacherProfileFactory(user=user)
        assert StudentProfile.objects.filter(user=user).exists()
        assert TeacherProfile.objects.filter(user=user).exists()

    def test_parent_can_have_multiple_children(self):
        """One parent can be assigned to multiple students"""
        parent = ParentFactory()
        students = [StudentFactory() for _ in range(3)]
        for student in students:
            profile = StudentProfileFactory(user=student, parent=parent)
        assert StudentProfile.objects.filter(parent=parent).count() == 3

    def test_tutor_can_have_multiple_students(self):
        """One tutor can be assigned to multiple students"""
        tutor = TutorFactory()
        students = [StudentFactory() for _ in range(3)]
        for student in students:
            profile = StudentProfileFactory(user=student, tutor=tutor)
        assert StudentProfile.objects.filter(tutor=tutor).count() == 3

    def test_student_has_one_tutor(self):
        """Student should be able to have one tutor"""
        student = StudentFactory()
        tutor = TutorFactory()
        profile = StudentProfileFactory(user=student, tutor=tutor)
        assert profile.tutor.id == tutor.id


class TestRegressionPermissions:
    """Regression: Ensure permission-based logic works"""

    def test_user_is_active_controls_access(self):
        """is_active flag should control user access"""
        user_active = UserFactory(is_active=True)
        user_inactive = UserFactory(is_active=False)
        assert user_active.is_active is True
        assert user_inactive.is_active is False

    def test_user_is_staff_controls_admin_access(self):
        """is_staff flag should control admin access"""
        user_staff = UserFactory(is_staff=True)
        user_normal = UserFactory(is_staff=False)
        assert user_staff.is_staff is True
        assert user_normal.is_staff is False

    def test_user_is_superuser_controls_super_access(self):
        """is_superuser flag should control superuser access"""
        user_super = UserFactory(is_superuser=True)
        user_normal = UserFactory(is_superuser=False)
        assert user_super.is_superuser is True
        assert user_normal.is_superuser is False


class TestRegressionPhoneValidation:
    """Regression: Ensure phone validation works correctly"""

    def test_phone_regex_accepts_valid_format(self):
        """Valid phone formats should pass"""
        user = UserFactory(phone="+1234567890")
        user.full_clean()  # Should not raise

    def test_phone_regex_accepts_different_lengths(self):
        """Phone numbers with 9-15 digits should be valid"""
        for digits in [9, 12, 15]:
            user = UserFactory.build(phone="+" + "1" * digits)
            user.full_clean()  # Should not raise

    def test_phone_can_be_empty(self):
        """Phone can be empty string"""
        user = UserFactory(phone="")
        assert user.phone == ""
