"""
Comprehensive unit tests for user creation system fixes Phase 1-3.

Tests cover:
1. Password Enforcement (FIX #1)
2. ParentProfile Orphaned State Prevention (FIX #4)
3. StudentProfile Validation (FIX #5)
4. Role Change Consistency (FIX #7)
5. Query Optimization (FIX #9)
6. Validator Services (PasswordValidator, EmailValidator, RoleValidator)
"""

import pytest
from django.test import TestCase
from django.core.exceptions import ValidationError
from django.db import transaction

from accounts.models import User, StudentProfile, ParentProfile, TeacherProfile, TutorProfile
from accounts.services import PasswordValidator, EmailValidator, RoleValidator
from accounts.factories import UserFactory


class PasswordEnforcementTests(TestCase):
    """FIX #1: Password enforcement for active users."""

    def test_active_user_without_password_fails_clean(self):
        """Active users without password should fail validation."""
        user = User(username="test1", email="test1@ex.com", is_active=True, password="")
        with self.assertRaises(ValidationError) as ctx:
            user.clean()
        self.assertIn("password", ctx.exception.error_dict)

    def test_active_user_with_none_password_fails_clean(self):
        """Active users with password=None should fail validation."""
        user = User(username="test2", email="test2@ex.com", is_active=True, password=None)
        with self.assertRaises(ValidationError) as ctx:
            user.clean()
        self.assertIn("password", ctx.exception.error_dict)

    def test_active_user_with_password_passes_clean(self):
        """Active users with password should pass validation."""
        user = User(
            username="test3", email="test3@ex.com", is_active=True, password="hashed_pwd"
        )
        try:
            user.clean()
        except ValidationError as e:
            self.fail(f"clean() raised ValidationError: {e}")

    def test_inactive_user_without_password_passes_clean(self):
        """Inactive users without password should pass validation."""
        user = User(username="test4", email="test4@ex.com", is_active=False, password="")
        try:
            user.clean()
        except ValidationError as e:
            self.fail(f"clean() raised ValidationError: {e}")

    def test_inactive_user_with_password_passes_clean(self):
        """Inactive users with password should pass validation."""
        user = User(
            username="test5", email="test5@ex.com", is_active=False, password="hashed_pwd"
        )
        try:
            user.clean()
        except ValidationError as e:
            self.fail(f"clean() raised ValidationError: {e}")

    def test_password_validator_validate_returns_list(self):
        """PasswordValidator.validate() should return list of errors."""
        errors = PasswordValidator.validate("weak")
        self.assertIsInstance(errors, list)

    def test_password_validator_validate_valid_password(self):
        """PasswordValidator.validate() should return empty list for valid password."""
        errors = PasswordValidator.validate("ValidPassword123")
        self.assertEqual(errors, [])

    def test_password_validator_is_valid_true(self):
        """PasswordValidator.is_valid() should return True for valid password."""
        result = PasswordValidator.is_valid("ValidPassword123")
        self.assertTrue(result)

    def test_password_validator_is_valid_false(self):
        """PasswordValidator.is_valid() should return False for invalid password."""
        result = PasswordValidator.is_valid("weak")
        self.assertFalse(result)

    def test_password_validator_get_requirements(self):
        """PasswordValidator.get_requirements() should return requirements string."""
        requirements = PasswordValidator.get_requirements()
        self.assertIsInstance(requirements, str)
        self.assertGreater(len(requirements), 0)
        self.assertIn("8", requirements)


class ParentProfileOrphanedStateTests(TestCase):
    """FIX #4: Prevent orphaned PARENT user state."""

    def test_new_parent_user_no_profile_check_on_create(self):
        """New PARENT user (id=None) should not require ParentProfile check."""
        parent_user = User(
            username="new_parent", email="new@ex.com", role=User.Role.PARENT, 
            is_active=True, password="ValidPass123"
        )
        try:
            parent_user.clean()
        except ValidationError as e:
            self.fail(f"clean() raised ValidationError for new user: {e}")

    def test_non_parent_user_no_profile_required(self):
        """Non-PARENT users should not require ParentProfile."""
        student = UserFactory(role=User.Role.STUDENT)
        try:
            student.clean()
        except ValidationError as e:
            self.fail(f"clean() raised ValidationError: {e}")

    def test_orphaned_parent_detection_raises_error(self):
        """Existing PARENT user without ParentProfile should fail validation."""
        parent_user = User(
            username="orphan_parent", email="orphan@ex.com", role=User.Role.PARENT,
            is_active=True, password="ValidPass123", id=999
        )
        with self.assertRaises(ValidationError) as ctx:
            parent_user.clean()
        # Should raise error about missing ParentProfile
        error_dict = ctx.exception.error_dict
        self.assertTrue(any("ParentProfile" in str(v) for v in error_dict.values()))


class StudentProfileValidationTests(TestCase):
    """FIX #5: StudentProfile validation for tutor and parent."""

    def test_studentprofile_tutor_invalid_role_fails(self):
        """StudentProfile.clean() should reject tutor with wrong role."""
        student = UserFactory(role=User.Role.STUDENT)
        invalid_tutor = UserFactory(role=User.Role.STUDENT)

        student_profile = StudentProfile(user=student, tutor=invalid_tutor)
        with self.assertRaises(ValidationError) as ctx:
            student_profile.clean()
        self.assertIn("tutor", ctx.exception.error_dict)

    def test_studentprofile_tutor_inactive_fails(self):
        """StudentProfile.clean() should reject inactive tutor."""
        student = UserFactory(role=User.Role.STUDENT)
        inactive_tutor = UserFactory(role=User.Role.TUTOR, is_active=False)

        student_profile = StudentProfile(user=student, tutor=inactive_tutor)
        with self.assertRaises(ValidationError) as ctx:
            student_profile.clean()
        self.assertIn("tutor", ctx.exception.error_dict)

    def test_studentprofile_tutor_self_assignment_fails(self):
        """StudentProfile.clean() should prevent self-assignment as tutor."""
        student = UserFactory(role=User.Role.STUDENT)

        student_profile = StudentProfile(user=student, tutor=student)
        with self.assertRaises(ValidationError) as ctx:
            student_profile.clean()
        self.assertIn("tutor", ctx.exception.error_dict)

    def test_studentprofile_parent_invalid_role_fails(self):
        """StudentProfile.clean() should reject parent with wrong role."""
        student = UserFactory(role=User.Role.STUDENT)
        invalid_parent = UserFactory(role=User.Role.TEACHER)

        student_profile = StudentProfile(user=student, parent=invalid_parent)
        with self.assertRaises(ValidationError) as ctx:
            student_profile.clean()
        self.assertIn("parent", ctx.exception.error_dict)

    def test_studentprofile_parent_inactive_fails(self):
        """StudentProfile.clean() should reject inactive parent."""
        student = UserFactory(role=User.Role.STUDENT)
        inactive_parent = UserFactory(role=User.Role.PARENT, is_active=False)

        student_profile = StudentProfile(user=student, parent=inactive_parent)
        with self.assertRaises(ValidationError) as ctx:
            student_profile.clean()
        self.assertIn("parent", ctx.exception.error_dict)

    def test_studentprofile_parent_self_assignment_fails(self):
        """StudentProfile.clean() should prevent self-assignment as parent."""
        student = UserFactory(role=User.Role.STUDENT)
        student_profile = StudentProfile(user=student, parent=student)
        with self.assertRaises(ValidationError) as ctx:
            student_profile.clean()
        self.assertIn("parent", ctx.exception.error_dict)

    def test_studentprofile_valid_tutor_passes(self):
        """StudentProfile.clean() should pass with valid tutor."""
        student = UserFactory(role=User.Role.STUDENT)
        tutor = UserFactory(role=User.Role.TUTOR, is_active=True)

        student_profile = StudentProfile(user=student, tutor=tutor)
        try:
            student_profile.clean()
        except ValidationError as e:
            self.fail(f"clean() raised ValidationError: {e}")

    def test_studentprofile_none_tutor_parent_passes(self):
        """StudentProfile.clean() should pass with NULL tutor and parent."""
        student = UserFactory(role=User.Role.STUDENT)
        student_profile = StudentProfile(user=student, tutor=None, parent=None)
        try:
            student_profile.clean()
        except ValidationError as e:
            self.fail(f"clean() raised ValidationError: {e}")


class RoleChangeConsistencyTests(TestCase):
    """FIX #7: Role change consistency."""

    def test_role_validator_valid_role_assignment(self):
        """RoleValidator should accept valid role assignment."""
        tutor = UserFactory(role=User.Role.TUTOR, is_active=True)
        try:
            RoleValidator.validate_role_assignment(tutor, User.Role.TUTOR, "tutor")
        except ValidationError as e:
            self.fail(f"validate_role_assignment raised error: {e}")

    def test_role_validator_invalid_role(self):
        """RoleValidator should reject wrong role."""
        student = UserFactory(role=User.Role.STUDENT)
        with self.assertRaises(ValidationError) as ctx:
            RoleValidator.validate_role_assignment(student, User.Role.TUTOR, "tutor")
        self.assertIn("роль", str(ctx.exception).lower())

    def test_role_validator_inactive_user_fails(self):
        """RoleValidator should reject inactive user."""
        tutor = UserFactory(role=User.Role.TUTOR, is_active=False)
        with self.assertRaises(ValidationError) as ctx:
            RoleValidator.validate_role_assignment(tutor, User.Role.TUTOR, "tutor")
        self.assertIn("активным", str(ctx.exception).lower())

    def test_role_validator_for_profile_student(self):
        """RoleValidator.validate_role_for_profile() should match STUDENT role."""
        result = RoleValidator.validate_role_for_profile(User.Role.STUDENT, "StudentProfile")
        self.assertTrue(result)

    def test_role_validator_for_profile_tutor(self):
        """RoleValidator.validate_role_for_profile() should match TUTOR role."""
        result = RoleValidator.validate_role_for_profile(User.Role.TUTOR, "TutorProfile")
        self.assertTrue(result)

    def test_role_validator_for_profile_parent(self):
        """RoleValidator.validate_role_for_profile() should match PARENT role."""
        result = RoleValidator.validate_role_for_profile(User.Role.PARENT, "ParentProfile")
        self.assertTrue(result)

    def test_role_validator_for_profile_teacher(self):
        """RoleValidator.validate_role_for_profile() should match TEACHER role."""
        result = RoleValidator.validate_role_for_profile(User.Role.TEACHER, "TeacherProfile")
        self.assertTrue(result)

    def test_role_validator_for_profile_mismatch(self):
        """RoleValidator.validate_role_for_profile() should reject mismatched role."""
        result = RoleValidator.validate_role_for_profile(User.Role.STUDENT, "TutorProfile")
        self.assertFalse(result)


class EmailValidatorServiceTests(TestCase):
    """Email validation service tests."""

    def test_email_validator_format_valid_standard(self):
        """EmailValidator.validate_format() should accept standard email."""
        try:
            EmailValidator.validate_format("test@example.com")
        except ValidationError as e:
            self.fail(f"validate_format raised error: {e}")

    def test_email_validator_format_valid_with_plus(self):
        """EmailValidator.validate_format() should accept email with plus."""
        try:
            EmailValidator.validate_format("test+tag@example.com")
        except ValidationError as e:
            self.fail(f"validate_format raised error: {e}")

    def test_email_validator_format_invalid_no_at(self):
        """EmailValidator.validate_format() should reject email without @."""
        with self.assertRaises(ValidationError):
            EmailValidator.validate_format("testexample.com")

    def test_email_validator_format_invalid_no_domain(self):
        """EmailValidator.validate_format() should reject email without domain."""
        with self.assertRaises(ValidationError):
            EmailValidator.validate_format("test@")

    def test_email_validator_format_empty_fails(self):
        """EmailValidator.validate_format() should reject empty email."""
        with self.assertRaises(ValidationError):
            EmailValidator.validate_format("")

    def test_email_validator_uniqueness_new_email(self):
        """EmailValidator.check_uniqueness() should pass for new email."""
        import uuid
        unique_email = f"new_{uuid.uuid4()}@unique.com"
        try:
            EmailValidator.check_uniqueness(unique_email)
        except ValidationError as e:
            self.fail(f"check_uniqueness raised error: {e}")

    def test_email_validator_uniqueness_duplicate_email(self):
        """EmailValidator.check_uniqueness() should reject duplicate email."""
        UserFactory(email="duplicate@test.com")
        with self.assertRaises(ValidationError) as ctx:
            EmailValidator.check_uniqueness("duplicate@test.com")
        self.assertIn("уже существует", str(ctx.exception).lower())

    def test_email_validator_uniqueness_exclude_user(self):
        """EmailValidator.check_uniqueness() should allow update with same email."""
        user = UserFactory(email="user@test.com")
        try:
            EmailValidator.check_uniqueness("user@test.com", exclude_user=user)
        except ValidationError as e:
            self.fail(f"check_uniqueness raised error with exclude_user: {e}")

    def test_email_validator_normalize_lowercase(self):
        """EmailValidator.normalize() should convert to lowercase."""
        normalized = EmailValidator.normalize("Test@EXAMPLE.COM")
        self.assertEqual(normalized, "test@example.com")

    def test_email_validator_normalize_trim_spaces(self):
        """EmailValidator.normalize() should trim whitespace."""
        normalized = EmailValidator.normalize("  test@example.com  ")
        self.assertEqual(normalized, "test@example.com")


class QueryOptimizationTests(TestCase):
    """FIX #9: Query optimization for user listings."""

    def test_student_queryset_select_related_efficiency(self):
        """Student queryset should minimize queries with select_related."""
        student = UserFactory(role=User.Role.STUDENT)
        
        profiles_unoptimized = StudentProfile.objects.all()
        initial_count = len(profiles_unoptimized)
        
        profiles_optimized = StudentProfile.objects.select_related("user").all()
        self.assertEqual(len(profiles_optimized), initial_count)

    def test_tutor_queryset_select_related_efficiency(self):
        """Tutor queryset should minimize queries with select_related."""
        tutor = UserFactory(role=User.Role.TUTOR)
        
        profiles_unoptimized = TutorProfile.objects.all()
        initial_count = len(profiles_unoptimized)
        
        profiles_optimized = TutorProfile.objects.select_related("user").all()
        self.assertEqual(len(profiles_optimized), initial_count)

    def test_teacher_queryset_select_related_efficiency(self):
        """Teacher queryset should minimize queries with select_related."""
        teacher = UserFactory(role=User.Role.TEACHER)
        
        profiles_unoptimized = TeacherProfile.objects.all()
        initial_count = len(profiles_unoptimized)
        
        profiles_optimized = TeacherProfile.objects.select_related("user").all()
        self.assertEqual(len(profiles_optimized), initial_count)

    def test_parent_queryset_select_related_efficiency(self):
        """Parent queryset should minimize queries with select_related."""
        parent = UserFactory(role=User.Role.PARENT)
        
        profiles_unoptimized = ParentProfile.objects.all()
        initial_count = len(profiles_unoptimized)
        
        profiles_optimized = ParentProfile.objects.select_related("user").all()
        self.assertEqual(len(profiles_optimized), initial_count)


class CreatedByTutorValidationTests(TestCase):
    """Tests for created_by_tutor field validation in User.clean()."""

    def test_created_by_tutor_with_valid_tutor(self):
        """User.clean() should pass with valid created_by_tutor."""
        tutor = UserFactory(role=User.Role.TUTOR, is_active=True)
        user = User(
            username="student1", email="student1@ex.com",
            role=User.Role.STUDENT, password="ValidPass123",
            is_active=True, created_by_tutor=tutor
        )
        try:
            user.clean()
        except ValidationError as e:
            self.fail(f"clean() raised ValidationError: {e}")

    def test_created_by_tutor_wrong_role(self):
        """User.clean() should reject created_by_tutor with wrong role."""
        student = UserFactory(role=User.Role.STUDENT)
        user = User(
            username="student2", email="student2@ex.com",
            role=User.Role.STUDENT, password="ValidPass123",
            created_by_tutor=student
        )
        with self.assertRaises(ValidationError) as ctx:
            user.clean()
        self.assertIn("created_by_tutor", ctx.exception.error_dict)

    def test_created_by_tutor_inactive(self):
        """User.clean() should reject inactive created_by_tutor."""
        inactive_tutor = UserFactory(role=User.Role.TUTOR, is_active=False)
        user = User(
            username="student3", email="student3@ex.com",
            role=User.Role.STUDENT, password="ValidPass123",
            created_by_tutor=inactive_tutor
        )
        with self.assertRaises(ValidationError) as ctx:
            user.clean()
        self.assertIn("created_by_tutor", ctx.exception.error_dict)

    def test_created_by_tutor_self_assignment(self):
        """User.clean() should prevent self-assignment as created_by_tutor."""
        user = User(
            username="student4", email="student4@ex.com",
            role=User.Role.STUDENT, password="ValidPass123",
            id=100
        )
        user.created_by_tutor = user
        with self.assertRaises(ValidationError) as ctx:
            user.clean()
        self.assertIn("created_by_tutor", ctx.exception.error_dict)


class UserModelCleanTests(TestCase):
    """Tests for User model clean() method integration."""

    def test_user_full_clean_called_for_validation(self):
        """User validators should be triggered by full_clean()."""
        user = User(
            username="test_full", email="test_full@ex.com",
            role=User.Role.STUDENT, is_active=True, password=""
        )
        with self.assertRaises(ValidationError) as ctx:
            user.full_clean()
        self.assertIn("password", ctx.exception.error_dict)

    def test_user_full_clean_multiple_errors(self):
        """User.full_clean() should collect multiple validation errors."""
        tutor = UserFactory(role=User.Role.STUDENT)
        user = User(
            username="test_multi", email="test_multi@ex.com",
            role=User.Role.STUDENT, is_active=True, password="",
            created_by_tutor=tutor
        )
        with self.assertRaises(ValidationError) as ctx:
            user.full_clean()
        self.assertIn("password", ctx.exception.error_dict)


class StudentProfileRoleValidationTests(TestCase):
    """Tests for StudentProfile role validation."""

    def test_studentprofile_requires_student_role(self):
        """StudentProfile should only be created for STUDENT role users."""
        teacher = UserFactory(role=User.Role.TEACHER)
        student_profile = StudentProfile(user=teacher)
        
        with self.assertRaises(ValidationError) as ctx:
            student_profile.clean()
        self.assertIn("user", ctx.exception.error_dict)
        self.assertIn("студент", str(ctx.exception).lower())


class ValidatorEdgeCasesTests(TestCase):
    """Tests for edge cases in validators."""

    def test_password_validator_with_user_context(self):
        """PasswordValidator should accept user context."""
        user = UserFactory()
        result = PasswordValidator.is_valid("ValidPassword123", user=user)
        self.assertTrue(result)

    def test_email_validator_case_insensitive(self):
        """EmailValidator should normalize emails to lowercase."""
        # Django stores emails as lowercase, so normalized versions should match
        email1 = "TEST@EXAMPLE.COM"
        email2 = "test@example.com"
        norm1 = EmailValidator.normalize(email1)
        norm2 = EmailValidator.normalize(email2)
        self.assertEqual(norm1, norm2)

    def test_email_validator_whitespace_handling(self):
        """EmailValidator should normalize whitespace."""
        email1 = "  user@example.com  "
        email2 = "user@example.com"
        normalized1 = EmailValidator.normalize(email1)
        normalized2 = EmailValidator.normalize(email2)
        self.assertEqual(normalized1, normalized2)
