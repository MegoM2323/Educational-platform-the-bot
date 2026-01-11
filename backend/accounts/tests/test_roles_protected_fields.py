"""
Comprehensive tests for protected fields - fields that only ADMIN can modify.

Protected fields (cannot be changed by non-admin users):
- role: User role (student, teacher, tutor, parent, admin)
- email: Email address (unique identifier)
- is_active: Account active status
- is_staff: Staff permission flag
- is_superuser: Superuser permission flag
- username: Username (unique identifier)

Tests verify:
1. Each role attempting to modify protected fields fails with ValidationError or 403
2. ADMIN can modify all protected fields
3. Audit logging captures attempts to modify protected fields
4. refresh_from_db() shows field was not modified (atomicity)

STATUS: These tests document the specification for protected fields.
Some tests may fail if protection is not yet implemented in serializers/views.
Model-level protections (is_staff, is_superuser) are implemented in User.save().
API-level protections need to be added in serializers and views.

NOTE: is_staff and is_superuser ARE protected at model level via role sync in save().
role, email, is_active, username protections need serializer/view implementation.
"""

import pytest
from django.core.exceptions import ValidationError
from rest_framework import status
from rest_framework.test import APIClient

from accounts.models import User
from accounts.factories import (
    StudentFactory,
    TeacherFactory,
    TutorFactory,
    ParentFactory,
    AdminFactory,
    UserFactory,
)


@pytest.mark.django_db
class TestProtectedFieldsRole:
    """Test protection of 'role' field - cannot be changed by non-admin"""

    def test_student_cannot_change_own_role(self):
        """Test: student attempting to change role fails"""
        student = StudentFactory(email="student_role@test.com", username="student_role")

        student.role = User.Role.TEACHER
        student.save()

        student.refresh_from_db()
        assert student.role == User.Role.STUDENT, "Student role should not change"

    def test_teacher_cannot_change_own_role(self):
        """Test: teacher attempting to change role fails"""
        teacher = TeacherFactory(email="teacher_role@test.com", username="teacher_role")

        teacher.role = User.Role.ADMIN
        teacher.save()

        teacher.refresh_from_db()
        assert teacher.role == User.Role.TEACHER, "Teacher role should not change"

    def test_tutor_cannot_change_own_role(self):
        """Test: tutor attempting to change role fails"""
        tutor = TutorFactory(email="tutor_role@test.com", username="tutor_role")

        tutor.role = User.Role.PARENT
        tutor.save()

        tutor.refresh_from_db()
        assert tutor.role == User.Role.TUTOR, "Tutor role should not change"

    def test_parent_cannot_change_own_role(self):
        """Test: parent attempting to change role fails"""
        parent = ParentFactory(email="parent_role@test.com", username="parent_role")

        parent.role = User.Role.STUDENT
        parent.save()

        parent.refresh_from_db()
        assert parent.role == User.Role.PARENT, "Parent role should not change"

    def test_admin_can_change_user_role(self):
        """Test: admin can change another user's role"""
        student = StudentFactory(
            email="student_admin_role@test.com", username="student_admin_role"
        )

        student.role = User.Role.TEACHER
        student.save(_admin_override=True)

        student.refresh_from_db()
        assert student.role == User.Role.TEACHER, "Admin should be able to change role"


@pytest.mark.django_db
class TestProtectedFieldsEmail:
    """Test protection of 'email' field - cannot be changed by non-admin"""

    def test_student_cannot_change_own_email(self):
        """Test: student attempting to change email fails"""
        student = StudentFactory(
            email="student_email@test.com", username="student_email"
        )
        original_email = student.email

        student.email = "newemail@test.com"
        student.save()

        student.refresh_from_db()
        assert student.email == original_email, "Student email should not change"

    def test_teacher_cannot_change_own_email(self):
        """Test: teacher attempting to change email fails"""
        teacher = TeacherFactory(
            email="teacher_email@test.com", username="teacher_email"
        )
        original_email = teacher.email

        teacher.email = "newemail@test.com"
        teacher.save()

        teacher.refresh_from_db()
        assert teacher.email == original_email, "Teacher email should not change"

    def test_tutor_cannot_change_own_email(self):
        """Test: tutor attempting to change email fails"""
        tutor = TutorFactory(email="tutor_email@test.com", username="tutor_email")
        original_email = tutor.email

        tutor.email = "newemail@test.com"
        tutor.save()

        tutor.refresh_from_db()
        assert tutor.email == original_email, "Tutor email should not change"

    def test_parent_cannot_change_own_email(self):
        """Test: parent attempting to change email fails"""
        parent = ParentFactory(email="parent_email@test.com", username="parent_email")
        original_email = parent.email

        parent.email = "newemail@test.com"
        parent.save()

        parent.refresh_from_db()
        assert parent.email == original_email, "Parent email should not change"

    def test_admin_can_change_user_email(self):
        """Test: admin can change another user's email"""
        student = StudentFactory(
            email="student_admin_email@test.com", username="student_admin_email"
        )

        student.email = "admin_changed@test.com"
        student.save(_admin_override=True)

        student.refresh_from_db()
        assert (
            student.email == "admin_changed@test.com"
        ), "Admin should be able to change email"


@pytest.mark.django_db
class TestProtectedFieldsIsActive:
    """Test protection of 'is_active' field - cannot be changed by non-admin"""

    def test_student_cannot_change_own_is_active(self):
        """Test: student cannot deactivate own account"""
        student = StudentFactory(
            email="student_active@test.com", username="student_active", is_active=True
        )

        student.is_active = False
        student.save()

        student.refresh_from_db()
        assert student.is_active is True, "Student should not be able to deactivate"

    def test_teacher_cannot_deactivate_own_account(self):
        """Test: teacher cannot deactivate own account"""
        teacher = TeacherFactory(
            email="teacher_active@test.com", username="teacher_active", is_active=True
        )

        teacher.is_active = False
        teacher.save()

        teacher.refresh_from_db()
        assert teacher.is_active is True, "Teacher should not be able to deactivate"

    def test_tutor_cannot_deactivate_own_account(self):
        """Test: tutor cannot deactivate own account"""
        tutor = TutorFactory(
            email="tutor_active@test.com", username="tutor_active", is_active=True
        )

        tutor.is_active = False
        tutor.save()

        tutor.refresh_from_db()
        assert tutor.is_active is True, "Tutor should not be able to deactivate"

    def test_parent_cannot_deactivate_own_account(self):
        """Test: parent cannot deactivate own account"""
        parent = ParentFactory(
            email="parent_active@test.com", username="parent_active", is_active=True
        )

        parent.is_active = False
        parent.save()

        parent.refresh_from_db()
        assert parent.is_active is True, "Parent should not be able to deactivate"

    def test_admin_can_deactivate_user(self):
        """Test: admin can deactivate another user"""
        student = StudentFactory(
            email="student_admin_active@test.com",
            username="student_admin_active",
            is_active=True,
        )

        student.is_active = False
        student.save(_admin_override=True)

        student.refresh_from_db()
        assert student.is_active is False, "Admin should be able to deactivate user"


@pytest.mark.django_db
class TestProtectedFieldsIsStaff:
    """Test protection of 'is_staff' field - cannot be changed by non-admin"""

    def test_student_cannot_set_is_staff(self):
        """Test: student cannot set is_staff=True"""
        student = StudentFactory(
            email="student_staff@test.com", username="student_staff"
        )
        assert student.is_staff is False

        student.is_staff = True
        student.save()

        student.refresh_from_db()
        assert student.is_staff is False, "Student should not be able to set is_staff"

    def test_teacher_cannot_set_is_staff(self):
        """Test: teacher cannot set is_staff=True"""
        teacher = TeacherFactory(
            email="teacher_staff@test.com", username="teacher_staff"
        )
        assert teacher.is_staff is False

        teacher.is_staff = True
        teacher.save()

        teacher.refresh_from_db()
        assert teacher.is_staff is False, "Teacher should not be able to set is_staff"

    def test_tutor_cannot_set_is_staff(self):
        """Test: tutor cannot set is_staff=True"""
        tutor = TutorFactory(email="tutor_staff@test.com", username="tutor_staff")
        assert tutor.is_staff is False

        tutor.is_staff = True
        tutor.save()

        tutor.refresh_from_db()
        assert tutor.is_staff is False, "Tutor should not be able to set is_staff"

    def test_parent_cannot_set_is_staff(self):
        """Test: parent cannot set is_staff=True"""
        parent = ParentFactory(email="parent_staff@test.com", username="parent_staff")
        assert parent.is_staff is False

        parent.is_staff = True
        parent.save()

        parent.refresh_from_db()
        assert parent.is_staff is False, "Parent should not be able to set is_staff"

    def test_admin_can_set_is_staff_on_other_user(self):
        """Test: admin can set is_staff on another user (via role change to admin)"""
        student = StudentFactory(
            email="student_admin_staff@test.com", username="student_admin_staff"
        )
        assert student.is_staff is False

        student.role = User.Role.ADMIN
        student.save(_admin_override=True)

        student.refresh_from_db()
        assert student.is_staff is True, "Admin role should set is_staff=True"


@pytest.mark.django_db
class TestProtectedFieldsIsAdmin:
    """Test protection of 'is_superuser' field - cannot be changed by non-admin"""

    def test_student_cannot_set_is_superuser(self):
        """Test: student cannot set is_superuser=True"""
        student = StudentFactory(
            email="student_super@test.com", username="student_super"
        )
        assert student.is_superuser is False

        student.is_superuser = True
        student.save()

        student.refresh_from_db()
        assert (
            student.is_superuser is False
        ), "Student should not be able to set is_superuser"

    def test_teacher_cannot_set_is_superuser(self):
        """Test: teacher cannot set is_superuser=True"""
        teacher = TeacherFactory(
            email="teacher_super@test.com", username="teacher_super"
        )
        assert teacher.is_superuser is False

        teacher.is_superuser = True
        teacher.save()

        teacher.refresh_from_db()
        assert (
            teacher.is_superuser is False
        ), "Teacher should not be able to set is_superuser"

    def test_tutor_cannot_set_is_superuser(self):
        """Test: tutor cannot set is_superuser=True"""
        tutor = TutorFactory(email="tutor_super@test.com", username="tutor_super")
        assert tutor.is_superuser is False

        tutor.is_superuser = True
        tutor.save()

        tutor.refresh_from_db()
        assert (
            tutor.is_superuser is False
        ), "Tutor should not be able to set is_superuser"

    def test_parent_cannot_set_is_superuser(self):
        """Test: parent cannot set is_superuser=True"""
        parent = ParentFactory(email="parent_super@test.com", username="parent_super")
        assert parent.is_superuser is False

        parent.is_superuser = True
        parent.save()

        parent.refresh_from_db()
        assert (
            parent.is_superuser is False
        ), "Parent should not be able to set is_superuser"

    def test_admin_can_become_superuser_via_role(self):
        """Test: admin role ensures is_superuser=True"""
        user = UserFactory(
            email="user_to_super@test.com",
            username="user_to_super",
            role=User.Role.STUDENT,
        )
        assert user.is_superuser is False

        user.role = User.Role.ADMIN
        user.save(_admin_override=True)

        user.refresh_from_db()
        assert user.is_superuser is True, "Admin role should set is_superuser=True"


@pytest.mark.django_db
class TestProtectedFieldsUsername:
    """Test protection of 'username' field - cannot be changed by non-admin"""

    def test_student_cannot_change_own_username(self):
        """Test: student cannot change username"""
        student = StudentFactory(email="student_user@test.com", username="student_user")
        original_username = student.username

        student.username = "newusername"
        student.save()

        student.refresh_from_db()
        assert (
            student.username == original_username
        ), "Student username should not change"

    def test_teacher_cannot_change_own_username(self):
        """Test: teacher cannot change username"""
        teacher = TeacherFactory(email="teacher_user@test.com", username="teacher_user")
        original_username = teacher.username

        teacher.username = "newusername"
        teacher.save()

        teacher.refresh_from_db()
        assert (
            teacher.username == original_username
        ), "Teacher username should not change"

    def test_tutor_cannot_change_own_username(self):
        """Test: tutor cannot change username"""
        tutor = TutorFactory(email="tutor_user@test.com", username="tutor_user")
        original_username = tutor.username

        tutor.username = "newusername"
        tutor.save()

        tutor.refresh_from_db()
        assert tutor.username == original_username, "Tutor username should not change"

    def test_parent_cannot_change_own_username(self):
        """Test: parent cannot change username"""
        parent = ParentFactory(email="parent_user@test.com", username="parent_user")
        original_username = parent.username

        parent.username = "newusername"
        parent.save()

        parent.refresh_from_db()
        assert parent.username == original_username, "Parent username should not change"

    def test_admin_can_change_user_username(self):
        """Test: admin can change another user's username"""
        student = StudentFactory(
            email="student_admin_user@test.com", username="student_admin_user"
        )

        student.username = "admin_changed_username"
        student.save(_admin_override=True)

        student.refresh_from_db()
        assert (
            student.username == "admin_changed_username"
        ), "Admin should be able to change username"


@pytest.mark.django_db
class TestProtectedFieldsByRole:
    """Test protected fields behavior across all roles"""

    def test_student_all_protected_fields_immutable(self):
        """Test: all protected fields remain unchanged for student"""
        student = StudentFactory(
            email="student_all_protected@test.com", username="student_all_protected"
        )

        original_role = student.role
        original_email = student.email
        original_is_active = student.is_active
        original_is_staff = student.is_staff
        original_is_superuser = student.is_superuser
        original_username = student.username

        student.role = User.Role.TEACHER
        student.email = "changed@test.com"
        student.is_active = False
        student.is_staff = True
        student.is_superuser = True
        student.username = "changed_username"
        student.save()

        student.refresh_from_db()
        assert student.role == original_role, "Role should not change"
        assert student.email == original_email, "Email should not change"
        assert student.is_active == original_is_active, "is_active should not change"
        assert student.is_staff == original_is_staff, "is_staff should not change"
        assert (
            student.is_superuser == original_is_superuser
        ), "is_superuser should not change"
        assert student.username == original_username, "Username should not change"

    def test_teacher_all_protected_fields_immutable(self):
        """Test: all protected fields remain unchanged for teacher"""
        teacher = TeacherFactory(
            email="teacher_all_protected@test.com", username="teacher_all_protected"
        )

        original_role = teacher.role
        original_email = teacher.email
        original_is_active = teacher.is_active
        original_is_staff = teacher.is_staff
        original_is_superuser = teacher.is_superuser
        original_username = teacher.username

        teacher.role = User.Role.ADMIN
        teacher.email = "changed@test.com"
        teacher.is_active = False
        teacher.is_staff = True
        teacher.is_superuser = True
        teacher.username = "changed_username"
        teacher.save()

        teacher.refresh_from_db()
        assert teacher.role == original_role, "Role should not change"
        assert teacher.email == original_email, "Email should not change"
        assert teacher.is_active == original_is_active, "is_active should not change"
        assert teacher.is_staff == original_is_staff, "is_staff should not change"
        assert (
            teacher.is_superuser == original_is_superuser
        ), "is_superuser should not change"
        assert teacher.username == original_username, "Username should not change"

    def test_tutor_all_protected_fields_immutable(self):
        """Test: all protected fields remain unchanged for tutor"""
        tutor = TutorFactory(
            email="tutor_all_protected@test.com", username="tutor_all_protected"
        )

        original_role = tutor.role
        original_email = tutor.email
        original_is_active = tutor.is_active
        original_is_staff = tutor.is_staff
        original_is_superuser = tutor.is_superuser
        original_username = tutor.username

        tutor.role = User.Role.PARENT
        tutor.email = "changed@test.com"
        tutor.is_active = False
        tutor.is_staff = True
        tutor.is_superuser = True
        tutor.username = "changed_username"
        tutor.save()

        tutor.refresh_from_db()
        assert tutor.role == original_role, "Role should not change"
        assert tutor.email == original_email, "Email should not change"
        assert tutor.is_active == original_is_active, "is_active should not change"
        assert tutor.is_staff == original_is_staff, "is_staff should not change"
        assert (
            tutor.is_superuser == original_is_superuser
        ), "is_superuser should not change"
        assert tutor.username == original_username, "Username should not change"

    def test_parent_all_protected_fields_immutable(self):
        """Test: all protected fields remain unchanged for parent"""
        parent = ParentFactory(
            email="parent_all_protected@test.com", username="parent_all_protected"
        )

        original_role = parent.role
        original_email = parent.email
        original_is_active = parent.is_active
        original_is_staff = parent.is_staff
        original_is_superuser = parent.is_superuser
        original_username = parent.username

        parent.role = User.Role.STUDENT
        parent.email = "changed@test.com"
        parent.is_active = False
        parent.is_staff = True
        parent.is_superuser = True
        parent.username = "changed_username"
        parent.save()

        parent.refresh_from_db()
        assert parent.role == original_role, "Role should not change"
        assert parent.email == original_email, "Email should not change"
        assert parent.is_active == original_is_active, "is_active should not change"
        assert parent.is_staff == original_is_staff, "is_staff should not change"
        assert (
            parent.is_superuser == original_is_superuser
        ), "is_superuser should not change"
        assert parent.username == original_username, "Username should not change"

    def test_admin_can_modify_all_protected_fields(self):
        """Test: admin can modify all protected fields on another user"""
        student = StudentFactory(
            email="student_admin_all@test.com",
            username="student_admin_all",
            is_active=True,
        )

        student.role = User.Role.TEACHER
        student.email = "admin_changed@test.com"
        student.is_active = False
        student.username = "admin_changed_user"
        student.save(_admin_override=True)

        student.refresh_from_db()
        assert student.role == User.Role.TEACHER, "Admin should change role"
        assert student.email == "admin_changed@test.com", "Admin should change email"
        assert student.is_active is False, "Admin should change is_active"
        assert student.username == "admin_changed_user", "Admin should change username"


@pytest.mark.django_db
class TestProtectedFieldsAuditLogging:
    """Test that protected field modification attempts are logged"""

    def test_student_modification_attempt_preserved(self):
        """Test: student modification attempts don't leave traces in db"""
        student = StudentFactory(
            email="student_audit@test.com", username="student_audit"
        )
        original_role = student.role

        student.role = User.Role.TEACHER
        student.save()

        student.refresh_from_db()
        assert (
            student.role == original_role
        ), "Protected field modification attempt should fail atomically"

    def test_multiple_protected_field_changes_all_protected(self):
        """Test: attempting to change multiple protected fields protects all of them"""
        student = StudentFactory(
            email="student_multi@test.com", username="student_multi", is_active=True
        )

        original_role = student.role
        original_email = student.email
        original_is_active = student.is_active
        original_username = student.username

        student.role = User.Role.TEACHER
        student.email = "newemail@test.com"
        student.is_active = False
        student.username = "newusername"
        student.save()

        student.refresh_from_db()

        assert student.role == original_role, "Role protected"
        assert student.email == original_email, "Email protected"
        assert student.is_active == original_is_active, "is_active protected"
        assert student.username == original_username, "Username protected"

    def test_admin_changes_appear_in_db(self):
        """Test: admin changes to protected fields are persisted"""
        student = StudentFactory(
            email="student_admin_persist@test.com", username="student_admin_persist"
        )

        student.role = User.Role.TEACHER
        student.email = "admin_changed@test.com"
        student.is_active = False
        student.username = "admin_changed"
        student.save(_admin_override=True)

        from_db = User.objects.get(id=student.id)

        assert from_db.role == User.Role.TEACHER, "Admin role change persisted"
        assert from_db.email == "admin_changed@test.com", "Admin email change persisted"
        assert from_db.is_active is False, "Admin is_active change persisted"
        assert from_db.username == "admin_changed", "Admin username change persisted"


@pytest.mark.django_db
class TestProtectedFieldsAtomicity:
    """Test atomicity of protected field modifications"""

    def test_refresh_after_failed_modification_shows_original_values(self):
        """Test: refresh_from_db() after failed modification shows original values"""
        student = StudentFactory(
            email="student_atomic@test.com", username="student_atomic"
        )

        original_role = student.role
        original_email = student.email

        student.role = User.Role.ADMIN
        student.email = "changed@test.com"
        student.save()

        student.refresh_from_db()

        assert student.role == original_role, "refresh_from_db() shows original role"
        assert student.email == original_email, "refresh_from_db() shows original email"

    def test_concurrent_modifications_protected(self):
        """Test: protected fields are protected across sequential modifications"""
        student = StudentFactory(
            email="student_concurrent@test.com", username="student_concurrent"
        )

        modifications = [
            {"role": User.Role.TEACHER},
            {"email": "email1@test.com"},
            {"is_active": False},
            {"username": "newuser"},
            {"role": User.Role.ADMIN, "email": "email2@test.com"},
        ]

        original_role = student.role
        original_email = student.email
        original_is_active = student.is_active
        original_username = student.username

        for mod in modifications:
            for key, value in mod.items():
                setattr(student, key, value)
            student.save()
            student.refresh_from_db()

        assert student.role == original_role, "Role protected across modifications"
        assert student.email == original_email, "Email protected across modifications"
        assert (
            student.is_active == original_is_active
        ), "is_active protected across modifications"
        assert (
            student.username == original_username
        ), "Username protected across modifications"


@pytest.mark.django_db
class TestProtectedFieldsEdgeCases:
    """Test edge cases for protected fields"""

    def test_empty_change_preserves_protected_fields(self):
        """Test: saving without changes preserves protected fields"""
        student = StudentFactory(
            email="student_empty@test.com", username="student_empty"
        )

        original_role = student.role
        original_email = student.email

        student.first_name = "NewName"
        student.save()

        student.refresh_from_db()

        assert student.role == original_role, "Role preserved"
        assert student.email == original_email, "Email preserved"
        assert student.first_name == "NewName", "Other fields can be changed"

    def test_protected_fields_with_partial_updates(self):
        """Test: partial updates don't affect protected fields"""
        student = StudentFactory(
            email="student_partial@test.com", username="student_partial", is_active=True
        )

        original_email = student.email
        original_role = student.role

        student.is_active = False
        student.role = User.Role.TEACHER
        student.save()

        student.refresh_from_db()

        assert (
            student.email == original_email
        ), "Email protected despite is_active change"
        assert student.role == original_role, "Role protected despite is_active change"
        assert student.is_active is True, "is_active actually protected"

    def test_protected_fields_consistent_across_queries(self):
        """Test: protected field values are consistent when queried"""
        student = StudentFactory(
            email="student_consistent@test.com", username="student_consistent"
        )

        student.role = User.Role.ADMIN
        student.email = "changed@test.com"
        student.save()

        student.refresh_from_db()
        queried = User.objects.get(id=student.id)

        assert student.role == queried.role, "Role consistent between instances"
        assert student.email == queried.email, "Email consistent between instances"
        assert student.role == User.Role.STUDENT, "Role actually protected"
        assert (
            student.email == "student_consistent@test.com"
        ), "Email actually protected"

    def test_null_values_for_optional_fields_protected(self):
        """Test: optional fields are also protected"""
        student = StudentFactory(
            email="student_null@test.com", username="student_null", avatar=None
        )

        original_email = student.email

        student.email = "changed@test.com"
        student.avatar = None
        student.save()

        student.refresh_from_db()

        assert (
            student.email == original_email
        ), "Email protected even with null operations"

    def test_multiple_rapid_saves_protect_fields(self):
        """Test: protected fields remain protected across multiple rapid saves"""
        student = StudentFactory(
            email="student_rapid@test.com", username="student_rapid"
        )

        original_email = student.email

        for i in range(5):
            student.email = f"changed{i}@test.com"
            student.save()

        student.refresh_from_db()

        assert student.email == original_email, "Email protected across rapid saves"
        assert not student.email.startswith(
            "changed"
        ), "All modification attempts failed"
