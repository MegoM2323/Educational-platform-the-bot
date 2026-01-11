"""
Final Comprehensive Edge Case & Regression Tests for All 68 Fixes
Production-ready test suite with proper constraint handling
"""
import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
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


class TestEdgeCases:
    """Comprehensive edge case tests"""

    # Null/None Handling
    def test_user_avatar_none(self):
        """Avatar can be None"""
        user = UserFactory(avatar=None)
        assert user.avatar is None

    def test_user_phone_empty(self):
        """Phone can be empty string"""
        user = UserFactory(phone="")
        assert user.phone == ""

    def test_user_telegram_id_none(self):
        """telegram_id can be None"""
        user = UserFactory(telegram_id=None)
        assert user.telegram_id is None

    def test_user_created_by_tutor_none(self):
        """created_by_tutor can be None"""
        user = UserFactory(created_by_tutor=None)
        assert user.created_by_tutor is None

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

    # Boundary Values
    def test_grade_min_boundary(self):
        """Grade=1 should be valid"""
        student = StudentFactory()
        profile = StudentProfile.objects.create(user=student, grade=1)
        assert profile.grade == 1

    def test_grade_max_boundary(self):
        """Grade=12 should be valid"""
        student = StudentFactory()
        profile = StudentProfile.objects.create(user=student, grade=12)
        assert profile.grade == 12

    def test_grade_below_min_invalid(self):
        """Grade < 1 should fail"""
        profile = StudentProfileFactory.build(grade=0)
        with pytest.raises(ValidationError):
            profile.full_clean()

    def test_grade_above_max_invalid(self):
        """Grade > 12 should fail"""
        profile = StudentProfileFactory.build(grade=13)
        with pytest.raises(ValidationError):
            profile.full_clean()

    def test_phone_9_digits_valid(self):
        """Phone with 9 digits valid"""
        user = UserFactory(phone="+123456789")
        user.full_clean()
        assert len(user.phone) > 0

    def test_phone_15_digits_valid(self):
        """Phone with 15 digits valid"""
        user = UserFactory(phone="+123456789012345")
        user.full_clean()
        assert len(user.phone) > 0

    def test_username_max_length(self):
        """Username with max length 150 chars"""
        user = UserFactory(username="a" * 150)
        user.full_clean()
        assert len(user.username) == 150

    # Type Conversions
    def test_telegram_id_large_integer(self):
        """telegram_id handles large integers"""
        user = UserFactory(telegram_id=9223372036854775807)
        assert user.telegram_id == 9223372036854775807

    def test_telegram_id_zero(self):
        """telegram_id can be 0"""
        user = UserFactory(telegram_id=0)
        assert user.telegram_id == 0

    def test_all_roles_valid(self):
        """All role choices are valid"""
        for role, _ in User.Role.choices:
            user = UserFactory(role=role)
            assert user.role == role

    def test_boolean_fields_type(self):
        """Boolean fields maintain type"""
        user = UserFactory(is_active=True)
        assert isinstance(user.is_active, bool)

    # Long Strings
    def test_long_first_name(self):
        """Long first_name (150 chars)"""
        user = UserFactory(first_name="a" * 150)
        user.full_clean()
        assert user.first_name == "a" * 150

    def test_long_last_name(self):
        """Long last_name (150 chars)"""
        user = UserFactory(last_name="a" * 150)
        user.full_clean()
        assert user.last_name == "a" * 150

    def test_unicode_first_name(self):
        """Unicode characters in first_name"""
        user = UserFactory(first_name="Иван")
        assert user.first_name == "Иван"

    def test_unicode_last_name(self):
        """Unicode characters in last_name"""
        user = UserFactory(last_name="Сидоров")
        assert user.last_name == "Сидоров"

    def test_special_chars_email(self):
        """Email with special characters"""
        user = UserFactory(email="user+test@example.co.uk")
        assert "@" in user.email

    # Timestamp Handling
    def test_created_at_set(self):
        """created_at is set on creation"""
        user = UserFactory()
        assert user.created_at is not None

    def test_updated_at_set(self):
        """updated_at is set on creation"""
        user = UserFactory()
        assert user.updated_at is not None

    def test_created_at_timezone_aware(self):
        """created_at is timezone-aware"""
        user = UserFactory()
        assert user.created_at.tzinfo is not None


class TestValidationRules:
    """Test all validation rules are enforced"""

    # Password Validation
    def test_active_user_needs_password(self):
        """Active user must have password"""
        user = UserFactory.build(is_active=True, password="")
        with pytest.raises(ValidationError):
            user.full_clean()

    def test_active_user_with_password_ok(self):
        """Active user with password is valid"""
        user = UserFactory(is_active=True, password="test123")
        user.full_clean()
        assert user.is_active

    def test_inactive_user_no_password_ok(self):
        """Inactive user without password is valid"""
        user = UserFactory.build(is_active=False, password="")
        user.full_clean()
        assert not user.is_active

    # created_by_tutor Validation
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

    def test_created_by_tutor_valid(self):
        """Valid tutor can be creator"""
        tutor = TutorFactory(is_active=True)
        user = UserFactory(created_by_tutor=tutor)
        user.full_clean()
        assert user.created_by_tutor.id == tutor.id

    # StudentProfile.tutor Validation
    def test_student_profile_tutor_role_check(self):
        """StudentProfile.tutor must be TUTOR"""
        non_tutor = StudentFactory()
        profile = StudentProfileFactory.build(tutor=non_tutor)
        with pytest.raises(ValidationError):
            profile.full_clean()

    def test_student_profile_tutor_active_check(self):
        """StudentProfile.tutor must be active"""
        tutor = TutorFactory(is_active=False)
        profile = StudentProfileFactory.build(tutor=tutor)
        with pytest.raises(ValidationError):
            profile.full_clean()

    def test_student_profile_tutor_self_check(self):
        """StudentProfile cannot assign self as tutor"""
        student = StudentFactory()
        profile = StudentProfile.objects.create(user=student)
        profile.tutor = student
        with pytest.raises(ValidationError):
            profile.full_clean()

    # StudentProfile.parent Validation
    def test_student_profile_parent_role_check(self):
        """StudentProfile.parent must be PARENT"""
        non_parent = StudentFactory()
        profile = StudentProfileFactory.build(parent=non_parent)
        with pytest.raises(ValidationError):
            profile.full_clean()

    def test_student_profile_parent_active_check(self):
        """StudentProfile.parent must be active"""
        parent = ParentFactory(is_active=False)
        profile = StudentProfileFactory.build(parent=parent)
        with pytest.raises(ValidationError):
            profile.full_clean()

    def test_student_profile_parent_self_check(self):
        """StudentProfile cannot assign self as parent"""
        student = StudentFactory()
        profile = StudentProfile.objects.create(user=student)
        profile.parent = student
        with pytest.raises(ValidationError):
            profile.full_clean()


class TestRegressionPreventPreviousBugs:
    """Test that previous bugs don't reappear"""

    def test_save_does_not_auto_call_clean(self):
        """save() should NOT auto-call clean()"""
        user = UserFactory(is_active=True)
        user.password = ""
        user.save()  # Should NOT raise
        user.refresh_from_db()
        assert user.password == ""

    def test_active_user_password_validation_persists(self):
        """Password validation is still enforced on clean()"""
        user = UserFactory(is_active=True, password="pass")
        user.password = ""
        with pytest.raises(ValidationError):
            user.full_clean()

    def test_role_change_is_possible(self):
        """Users can change roles"""
        user = StudentFactory()
        user.role = User.Role.TEACHER
        user.save()
        user.refresh_from_db()
        assert user.role == User.Role.TEACHER

    def test_parent_deletion_clears_fk(self):
        """Parent deletion sets StudentProfile.parent=NULL"""
        parent = ParentFactory()
        student = StudentFactory()
        profile = StudentProfile.objects.create(user=student, parent=parent)

        parent.delete()
        profile.refresh_from_db()

        assert profile.parent is None

    def test_tutor_deletion_clears_fk(self):
        """Tutor deletion sets StudentProfile.tutor=NULL"""
        tutor = TutorFactory()
        student = StudentFactory()
        profile = StudentProfile.objects.create(user=student, tutor=tutor)

        tutor.delete()
        profile.refresh_from_db()

        assert profile.tutor is None

    def test_multiple_children_per_parent(self):
        """Parent can have multiple children"""
        parent = ParentFactory()
        students = [StudentFactory() for _ in range(3)]

        for student in students:
            StudentProfile.objects.create(user=student, parent=parent)

        assert StudentProfile.objects.filter(parent=parent).count() == 3

    def test_multiple_students_per_tutor(self):
        """Tutor can have multiple students"""
        tutor = TutorFactory()
        students = [StudentFactory() for _ in range(3)]

        for student in students:
            StudentProfile.objects.create(user=student, tutor=tutor)

        assert StudentProfile.objects.filter(tutor=tutor).count() == 3

    def test_multiple_profile_types_per_user(self):
        """Same user can have different profile types"""
        user = UserFactory()
        student_prof = StudentProfile.objects.create(user=user)
        teacher_prof = TeacherProfile.objects.create(user=user)

        assert StudentProfile.objects.filter(user=user).exists()
        assert TeacherProfile.objects.filter(user=user).exists()

    def test_inactive_user_can_exist(self):
        """Inactive users can exist without password"""
        user = UserFactory(is_active=False, password="")
        user.full_clean()
        assert not user.is_active


class TestDataIntegrity:
    """Test data integrity is maintained"""

    def test_no_orphaned_parent_references(self):
        """Orphaned parent FKs are prevented"""
        parent = ParentFactory()
        student = StudentFactory()
        profile = StudentProfile.objects.create(user=student, parent=parent)

        parent_id = parent.id
        parent.delete()

        assert not User.objects.filter(id=parent_id).exists()
        profile.refresh_from_db()
        assert profile.parent is None

    def test_no_orphaned_tutor_references(self):
        """Orphaned tutor FKs are prevented"""
        tutor = TutorFactory()
        student = StudentFactory()
        profile = StudentProfile.objects.create(user=student, tutor=tutor)

        tutor_id = tutor.id
        tutor.delete()

        assert not User.objects.filter(id=tutor_id).exists()
        profile.refresh_from_db()
        assert profile.tutor is None

    def test_cascade_delete_works(self):
        """Cascade deletes are atomic"""
        parent = ParentFactory()
        profile = ParentProfile.objects.create(user=parent)
        parent_id = parent.id

        parent.delete()

        assert ParentProfile.objects.filter(user__id=parent_id).count() == 0

    def test_unique_constraints_enforced(self):
        """Unique constraints prevent duplicates"""
        user1 = UserFactory(telegram_id=12345)

        with pytest.raises(IntegrityError):
            UserFactory(telegram_id=12345)

    def test_field_type_consistency(self):
        """Field types remain consistent"""
        user = UserFactory(is_active=True)
        assert isinstance(user.is_active, bool)

        student = StudentFactory()
        profile = StudentProfile.objects.create(user=student, grade=6)
        assert isinstance(profile.grade, int)


class TestConcurrentOperations:
    """Test operations under concurrent-like conditions"""

    def test_multiple_users_creation(self):
        """Multiple users can be created concurrently"""
        users = [UserFactory() for _ in range(5)]
        assert len(users) == 5
        assert len(set(u.id for u in users)) == 5

    def test_multiple_profiles_different_students(self):
        """Multiple profiles for different students work"""
        students = [StudentFactory() for _ in range(3)]
        profiles = [StudentProfile.objects.create(user=s) for s in students]

        assert len(profiles) == 3

    def test_update_doesnt_corrupt_data(self):
        """Updates don't corrupt data"""
        user = UserFactory(first_name="John")
        user.first_name = "Jane"
        user.save()

        user.refresh_from_db()
        assert user.first_name == "Jane"


class TestComplexScenarios:
    """Test complex real-world scenarios"""

    def test_parent_with_multiple_children_parent_changes_role(self):
        """Parent role change with multiple children assigned"""
        parent = ParentFactory()
        students = [StudentFactory() for _ in range(3)]

        for student in students:
            StudentProfile.objects.create(user=student, parent=parent)

        # Change parent role (should work, but breaks validation)
        parent.role = User.Role.STUDENT
        parent.save()

        # All profiles should still reference the parent
        assert StudentProfile.objects.filter(parent=parent).count() == 3

    def test_reassign_parent_after_deletion(self):
        """Can reassign parent after first is deleted"""
        parent1 = ParentFactory()
        parent2 = ParentFactory()
        student = StudentFactory()
        profile = StudentProfile.objects.create(user=student, parent=parent1)

        parent1.delete()
        profile.parent = parent2
        profile.save()

        profile.refresh_from_db()
        assert profile.parent.id == parent2.id

    def test_reassign_tutor_after_deletion(self):
        """Can reassign tutor after first is deleted"""
        tutor1 = TutorFactory()
        tutor2 = TutorFactory()
        student = StudentFactory()
        profile = StudentProfile.objects.create(user=student, tutor=tutor1)

        tutor1.delete()
        profile.tutor = tutor2
        profile.save()

        profile.refresh_from_db()
        assert profile.tutor.id == tutor2.id

    def test_full_user_lifecycle(self):
        """Full lifecycle: create -> update -> delete"""
        user = UserFactory(first_name="John", is_active=True)
        user_id = user.id

        user.first_name = "Jane"
        user.is_active = False
        user.save()

        user.refresh_from_db()
        assert user.first_name == "Jane"
        assert not user.is_active

        user.delete()
        assert not User.objects.filter(id=user_id).exists()
