"""
Comprehensive Test Suite for All 68 Fixes
Tests edge cases, regressions, and data integrity
Handles unique constraints on StudentProfile.user (one profile per user)
"""
import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError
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


class TestEdgeCasesNullHandling:
    """Test edge cases: null/None values"""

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


class TestEdgeCasesBoundaryValues:
    """Test edge cases: boundary values and limits"""

    def test_grade_min_boundary(self):
        """Grade=1 is valid (minimum)"""
        student = StudentFactory()
        profile = StudentProfile.objects.create(user=student, grade=1)
        assert profile.grade == 1

    def test_grade_max_boundary(self):
        """Grade=12 is valid (maximum)"""
        student = StudentFactory()
        profile = StudentProfile.objects.create(user=student, grade=12)
        assert profile.grade == 12

    def test_grade_below_min_invalid(self):
        """Grade < 1 fails validation"""
        profile = StudentProfileFactory.build(grade=0)
        with pytest.raises(ValidationError):
            profile.full_clean()

    def test_grade_above_max_invalid(self):
        """Grade > 12 fails validation"""
        profile = StudentProfileFactory.build(grade=13)
        with pytest.raises(ValidationError):
            profile.full_clean()

    def test_phone_valid_formats(self):
        """Phone with valid formats"""
        user1 = UserFactory(phone="+123456789")  # 9 digits
        user1.full_clean()

        user2 = UserFactory(phone="+123456789012345")  # 15 digits
        user2.full_clean()

    def test_username_max_length(self):
        """Username at max length (150 chars)"""
        user = UserFactory(username="a" * 150)
        user.full_clean()
        assert len(user.username) == 150

    def test_telegram_id_large_integer(self):
        """telegram_id handles large integers"""
        user = UserFactory(telegram_id=9223372036854775807)
        assert user.telegram_id == 9223372036854775807

    def test_telegram_id_zero(self):
        """telegram_id can be 0"""
        user = UserFactory(telegram_id=0)
        assert user.telegram_id == 0


class TestEdgeCasesTypeConversions:
    """Test edge cases: type conversions"""

    def test_all_role_choices_valid(self):
        """All role choices are valid"""
        for role, _ in User.Role.choices:
            user = UserFactory(role=role)
            assert user.role == role

    def test_boolean_fields(self):
        """Boolean fields maintain type"""
        user = UserFactory(is_active=True)
        assert isinstance(user.is_active, bool)
        assert user.is_active is True

    def test_integer_grade_field(self):
        """Grade field maintains integer type"""
        student = StudentFactory()
        profile = StudentProfile.objects.create(user=student, grade=6)
        assert isinstance(profile.grade, int)


class TestEdgeCasesLongStrings:
    """Test edge cases: long strings and unicode"""

    def test_long_first_name(self):
        """First name with max length (150 chars)"""
        user = UserFactory(first_name="a" * 150)
        user.full_clean()
        assert user.first_name == "a" * 150

    def test_long_last_name(self):
        """Last name with max length (150 chars)"""
        user = UserFactory(last_name="a" * 150)
        user.full_clean()
        assert user.last_name == "a" * 150

    def test_unicode_first_name(self):
        """Unicode in first_name"""
        user = UserFactory(first_name="Иван")
        assert user.first_name == "Иван"

    def test_unicode_last_name(self):
        """Unicode in last_name"""
        user = UserFactory(last_name="Сидоров")
        assert user.last_name == "Сидоров"

    def test_special_chars_email(self):
        """Email with special characters"""
        user = UserFactory(email="user+test@example.co.uk")
        assert "@" in user.email


class TestValidationRulesPassword:
    """Test password validation rules"""

    def test_active_user_needs_password(self):
        """Active user must have password"""
        user = UserFactory.build(is_active=True, password="")
        with pytest.raises(ValidationError):
            user.full_clean()

    def test_active_user_with_password_valid(self):
        """Active user with password is valid"""
        user = UserFactory(is_active=True, password="test123")
        user.full_clean()

    def test_inactive_user_no_password_valid(self):
        """Inactive user without password is valid"""
        user = UserFactory.build(is_active=False, password="")
        user.full_clean()

    def test_inactive_user_with_password_valid(self):
        """Inactive user with password is valid"""
        user = UserFactory(is_active=False, password="test123")
        user.full_clean()


class TestValidationRulesCreatedByTutor:
    """Test created_by_tutor validation"""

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
        """User cannot be self-referential as creator"""
        user = UserFactory(role=User.Role.TUTOR)
        user.created_by_tutor = user
        with pytest.raises(ValidationError):
            user.full_clean()

    def test_created_by_tutor_valid_active_tutor(self):
        """Valid active tutor as creator"""
        tutor = TutorFactory(is_active=True)
        user = UserFactory(created_by_tutor=tutor)
        user.full_clean()
        assert user.created_by_tutor.id == tutor.id


class TestValidationRulesStudentProfileTutor:
    """Test StudentProfile.tutor validation"""

    def test_tutor_must_have_tutor_role(self):
        """StudentProfile.tutor must be TUTOR"""
        non_tutor = StudentFactory()
        profile = StudentProfileFactory.build(tutor=non_tutor)
        with pytest.raises(ValidationError):
            profile.full_clean()

    def test_tutor_must_be_active(self):
        """StudentProfile.tutor must be active"""
        tutor = TutorFactory(is_active=False)
        profile = StudentProfileFactory.build(tutor=tutor)
        with pytest.raises(ValidationError):
            profile.full_clean()

    def test_tutor_cannot_be_self(self):
        """StudentProfile cannot assign self as tutor"""
        student = StudentFactory()
        profile = StudentProfile.objects.create(user=student)
        profile.tutor = student
        with pytest.raises(ValidationError):
            profile.full_clean()

    def test_valid_tutor_assignment(self):
        """Valid tutor assignment"""
        tutor = TutorFactory(is_active=True)
        student = StudentFactory()
        profile = StudentProfile.objects.create(user=student, tutor=tutor)
        assert profile.tutor.id == tutor.id


class TestValidationRulesStudentProfileParent:
    """Test StudentProfile.parent validation"""

    def test_parent_must_have_parent_role(self):
        """StudentProfile.parent must be PARENT"""
        non_parent = StudentFactory()
        profile = StudentProfileFactory.build(parent=non_parent)
        with pytest.raises(ValidationError):
            profile.full_clean()

    def test_parent_must_be_active(self):
        """StudentProfile.parent must be active"""
        parent = ParentFactory(is_active=False)
        profile = StudentProfileFactory.build(parent=parent)
        with pytest.raises(ValidationError):
            profile.full_clean()

    def test_parent_cannot_be_self(self):
        """StudentProfile cannot assign self as parent"""
        student = StudentFactory()
        profile = StudentProfile.objects.create(user=student)
        profile.parent = student
        with pytest.raises(ValidationError):
            profile.full_clean()

    def test_valid_parent_assignment(self):
        """Valid parent assignment"""
        parent = ParentFactory(is_active=True)
        student = StudentFactory()
        profile = StudentProfile.objects.create(user=student, parent=parent)
        assert profile.parent.id == parent.id


class TestRegressionPreviousBugs:
    """Test that previous bugs don't reappear"""

    def test_save_does_not_auto_validate(self):
        """save() should NOT call full_clean()"""
        user = UserFactory(is_active=True)
        user.password = ""
        user.save()  # Should NOT raise
        user.refresh_from_db()
        assert user.password == ""

    def test_full_clean_validates_password(self):
        """full_clean() SHOULD validate password"""
        user = UserFactory(is_active=True, password="pass")
        user.password = ""
        with pytest.raises(ValidationError):
            user.full_clean()

    def test_role_changes_work(self):
        """User role changes are possible"""
        user = StudentFactory()
        original_role = user.role

        user.role = User.Role.TEACHER
        user.save()

        user.refresh_from_db()
        assert user.role == User.Role.TEACHER
        assert user.role != original_role

    def test_parent_deletion_nullifies_fk(self):
        """Parent deletion sets StudentProfile.parent=NULL"""
        parent = ParentFactory()
        student = StudentFactory()
        profile = StudentProfile.objects.create(user=student, parent=parent)

        parent.delete()
        profile.refresh_from_db()

        assert profile.parent is None

    def test_tutor_deletion_nullifies_fk(self):
        """Tutor deletion sets StudentProfile.tutor=NULL"""
        tutor = TutorFactory()
        student = StudentFactory()
        profile = StudentProfile.objects.create(user=student, tutor=tutor)

        tutor.delete()
        profile.refresh_from_db()

        assert profile.tutor is None

    def test_can_have_multiple_children_per_parent(self):
        """One parent can have multiple children"""
        parent = ParentFactory()
        students = [StudentFactory() for _ in range(3)]

        for student in students:
            StudentProfile.objects.create(user=student, parent=parent)

        assert StudentProfile.objects.filter(parent=parent).count() == 3

    def test_can_have_multiple_students_per_tutor(self):
        """One tutor can have multiple students"""
        tutor = TutorFactory()
        students = [StudentFactory() for _ in range(3)]

        for student in students:
            StudentProfile.objects.create(user=student, tutor=tutor)

        assert StudentProfile.objects.filter(tutor=tutor).count() == 3


class TestDataIntegrityOrphaning:
    """Test orphaned reference prevention"""

    def test_no_orphaned_parent_references(self):
        """Orphaned parent references prevented"""
        parent = ParentFactory()
        student = StudentFactory()
        profile = StudentProfile.objects.create(user=student, parent=parent)

        parent_id = parent.id
        parent.delete()

        assert not User.objects.filter(id=parent_id).exists()
        profile.refresh_from_db()
        assert profile.parent is None

    def test_no_orphaned_tutor_references(self):
        """Orphaned tutor references prevented"""
        tutor = TutorFactory()
        student = StudentFactory()
        profile = StudentProfile.objects.create(user=student, tutor=tutor)

        tutor_id = tutor.id
        tutor.delete()

        assert not User.objects.filter(id=tutor_id).exists()
        profile.refresh_from_db()
        assert profile.tutor is None

    def test_cascade_delete_parent_profile(self):
        """Parent deletion cascades to ParentProfile"""
        parent = ParentFactory()
        profile = ParentProfile.objects.create(user=parent)
        parent_id = parent.id

        parent.delete()

        assert ParentProfile.objects.filter(user__id=parent_id).count() == 0

    def test_cascade_delete_tutor_profile(self):
        """Tutor deletion cascades to TutorProfile"""
        tutor = TutorFactory()
        profile = TutorProfile.objects.create(user=tutor)
        tutor_id = tutor.id

        tutor.delete()

        assert TutorProfile.objects.filter(user__id=tutor_id).count() == 0

    def test_cascade_delete_student_profile(self):
        """Student deletion cascades to StudentProfile"""
        student = StudentFactory()
        profile = StudentProfile.objects.create(user=student)
        student_id = student.id

        student.delete()

        assert StudentProfile.objects.filter(user__id=student_id).count() == 0


class TestDataIntegrityConstraints:
    """Test unique and integrity constraints"""

    def test_telegram_id_unique(self):
        """telegram_id must be unique"""
        user1 = UserFactory(telegram_id=12345)
        with pytest.raises(IntegrityError):
            UserFactory(telegram_id=12345)

    def test_username_unique(self):
        """username must be unique"""
        user1 = UserFactory(username="testuser")
        with pytest.raises(IntegrityError):
            UserFactory(username="testuser")

    def test_email_unique(self):
        """email must be unique"""
        user1 = UserFactory(email="test@example.com")
        with pytest.raises(IntegrityError):
            UserFactory(email="test@example.com")


class TestDataIntegrityConsistency:
    """Test data consistency"""

    def test_boolean_field_type(self):
        """Boolean fields maintain type"""
        user = UserFactory(is_active=True)
        assert isinstance(user.is_active, bool)

        user.is_active = False
        user.save()
        user.refresh_from_db()
        assert isinstance(user.is_active, bool)

    def test_integer_field_type(self):
        """Integer fields maintain type"""
        student = StudentFactory()
        profile = StudentProfile.objects.create(user=student, grade=6)
        assert isinstance(profile.grade, int)

        profile.grade = 9
        profile.save()
        profile.refresh_from_db()
        assert isinstance(profile.grade, int)

    def test_datetime_field_type(self):
        """DateTime fields are timezone-aware"""
        user = UserFactory()
        assert user.created_at.tzinfo is not None
        assert user.updated_at.tzinfo is not None


class TestComplexScenarios:
    """Test complex real-world scenarios"""

    def test_reassign_parent_after_first_deleted(self):
        """Can reassign parent after original deleted"""
        parent1 = ParentFactory()
        parent2 = ParentFactory()
        student = StudentFactory()
        profile = StudentProfile.objects.create(user=student, parent=parent1)

        parent1.delete()
        profile.parent = parent2
        profile.save()

        profile.refresh_from_db()
        assert profile.parent.id == parent2.id

    def test_reassign_tutor_after_first_deleted(self):
        """Can reassign tutor after original deleted"""
        tutor1 = TutorFactory()
        tutor2 = TutorFactory()
        student = StudentFactory()
        profile = StudentProfile.objects.create(user=student, tutor=tutor1)

        tutor1.delete()
        profile.tutor = tutor2
        profile.save()

        profile.refresh_from_db()
        assert profile.tutor.id == tutor2.id

    def test_user_full_lifecycle(self):
        """Full user lifecycle: create -> update -> delete"""
        user = UserFactory(first_name="John", is_active=True)
        user_id = user.id

        user.first_name = "Jane"
        user.save()

        user.refresh_from_db()
        assert user.first_name == "Jane"

        user.delete()
        assert not User.objects.filter(id=user_id).exists()

    def test_parent_with_multiple_children(self):
        """Parent-children relationship"""
        parent = ParentFactory()
        students = [StudentFactory() for _ in range(3)]

        for student in students:
            StudentProfile.objects.create(user=student, parent=parent)

        # Query children
        children_profiles = StudentProfile.objects.filter(parent=parent)
        assert children_profiles.count() == 3
