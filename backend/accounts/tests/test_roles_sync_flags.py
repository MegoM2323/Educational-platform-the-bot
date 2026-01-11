import pytest
from django.db import IntegrityError
from django.core.exceptions import ValidationError

from accounts.models import User
from accounts.factories import (
    AdminFactory,
    UserFactory,
    StudentFactory,
    TeacherFactory,
    TutorFactory,
    ParentFactory,
)


@pytest.mark.django_db
class TestSyncFlagsOnCreation:
    """Test that role is synced with is_staff/is_superuser on user creation"""

    def test_admin_creation_sets_is_staff_and_is_superuser(self):
        """Test role=admin → is_staff=True, is_superuser=True"""
        admin = AdminFactory(email="admin_creation@test.com", username="admin_creation")

        assert admin.role == User.Role.ADMIN
        assert admin.is_staff is True
        assert admin.is_superuser is True

    def test_student_creation_clears_flags(self):
        """Test role=student → is_staff=False, is_superuser=False"""
        student = StudentFactory(
            email="student_creation@test.com", username="student_creation"
        )

        assert student.role == User.Role.STUDENT
        assert student.is_staff is False
        assert student.is_superuser is False

    def test_teacher_creation_clears_flags(self):
        """Test role=teacher → is_staff=False, is_superuser=False"""
        teacher = TeacherFactory(
            email="teacher_creation@test.com", username="teacher_creation"
        )

        assert teacher.role == User.Role.TEACHER
        assert teacher.is_staff is False
        assert teacher.is_superuser is False

    def test_tutor_creation_clears_flags(self):
        """Test role=tutor → is_staff=False, is_superuser=False"""
        tutor = TutorFactory(email="tutor_creation@test.com", username="tutor_creation")

        assert tutor.role == User.Role.TUTOR
        assert tutor.is_staff is False
        assert tutor.is_superuser is False

    def test_parent_creation_clears_flags(self):
        """Test role=parent → is_staff=False, is_superuser=False"""
        parent = ParentFactory(
            email="parent_creation@test.com", username="parent_creation"
        )

        assert parent.role == User.Role.PARENT
        assert parent.is_staff is False
        assert parent.is_superuser is False

    def test_direct_user_creation_with_admin_role(self):
        """Test creating user directly with role=admin via User.objects.create()"""
        user = User.objects.create_user(
            username="direct_admin",
            email="direct_admin@test.com",
            password="testpass123!",
            role=User.Role.ADMIN,
        )

        assert user.role == User.Role.ADMIN
        assert user.is_staff is True
        assert user.is_superuser is True

    def test_direct_user_creation_with_student_role(self):
        """Test creating user directly with role=student via User.objects.create_user()"""
        user = User.objects.create_user(
            username="direct_student",
            email="direct_student@test.com",
            password="testpass123!",
            role=User.Role.STUDENT,
        )

        assert user.role == User.Role.STUDENT
        assert user.is_staff is False
        assert user.is_superuser is False

    def test_all_roles_consistent_flags(self):
        """Test that all non-admin roles have False flags"""
        users = {
            User.Role.STUDENT: StudentFactory(username="allroles_student"),
            User.Role.TEACHER: TeacherFactory(username="allroles_teacher"),
            User.Role.TUTOR: TutorFactory(username="allroles_tutor"),
            User.Role.PARENT: ParentFactory(username="allroles_parent"),
        }

        for role, user in users.items():
            assert user.role == role
            assert user.is_staff is False, f"Role {role} should have is_staff=False"
            assert (
                user.is_superuser is False
            ), f"Role {role} should have is_superuser=False"


@pytest.mark.django_db
class TestSyncFlagsOnUpdate:
    """Test flag synchronization when role is updated"""

    def test_update_student_to_admin_sets_flags(self):
        """Test changing role from student → admin sets both flags"""
        student = StudentFactory(
            email="student_to_admin@test.com", username="student_to_admin"
        )
        assert student.is_staff is False
        assert student.is_superuser is False

        student.role = User.Role.ADMIN
        student.save()

        student.refresh_from_db()
        assert student.role == User.Role.ADMIN
        assert student.is_staff is True
        assert student.is_superuser is True

    def test_update_admin_to_student_clears_flags(self):
        """Test changing role from admin → student clears both flags"""
        admin = AdminFactory(
            email="admin_to_student@test.com", username="admin_to_student"
        )
        assert admin.is_staff is True
        assert admin.is_superuser is True

        admin.role = User.Role.STUDENT
        admin.save()

        admin.refresh_from_db()
        assert admin.role == User.Role.STUDENT
        assert admin.is_staff is False
        assert admin.is_superuser is False

    def test_update_admin_to_teacher_clears_flags(self):
        """Test changing role from admin → teacher clears both flags"""
        admin = AdminFactory(
            email="admin_to_teacher@test.com", username="admin_to_teacher"
        )
        assert admin.is_staff is True
        assert admin.is_superuser is True

        admin.role = User.Role.TEACHER
        admin.save()

        admin.refresh_from_db()
        assert admin.role == User.Role.TEACHER
        assert admin.is_staff is False
        assert admin.is_superuser is False

    def test_update_teacher_to_admin_sets_flags(self):
        """Test changing role from teacher → admin sets both flags"""
        teacher = TeacherFactory(
            email="teacher_to_admin@test.com", username="teacher_to_admin"
        )
        assert teacher.is_staff is False
        assert teacher.is_superuser is False

        teacher.role = User.Role.ADMIN
        teacher.save()

        teacher.refresh_from_db()
        assert teacher.role == User.Role.ADMIN
        assert teacher.is_staff is True
        assert teacher.is_superuser is True

    def test_update_tutor_to_parent_keeps_flags_false(self):
        """Test changing role from tutor → parent keeps flags False"""
        tutor = TutorFactory(
            email="tutor_to_parent@test.com", username="tutor_to_parent"
        )
        assert tutor.is_staff is False
        assert tutor.is_superuser is False

        tutor.role = User.Role.PARENT
        tutor.save()

        tutor.refresh_from_db()
        assert tutor.role == User.Role.PARENT
        assert tutor.is_staff is False
        assert tutor.is_superuser is False

    def test_multiple_role_changes(self):
        """Test multiple consecutive role changes maintain flag sync"""
        user = StudentFactory(email="multi_role@test.com", username="multi_role")

        user.role = User.Role.ADMIN
        user.save()
        assert user.is_staff is True and user.is_superuser is True

        user.role = User.Role.TEACHER
        user.save()
        assert user.is_staff is False and user.is_superuser is False

        user.role = User.Role.ADMIN
        user.save()
        assert user.is_staff is True and user.is_superuser is True

        user.role = User.Role.TUTOR
        user.save()
        assert user.is_staff is False and user.is_superuser is False

        user.refresh_from_db()
        assert user.role == User.Role.TUTOR
        assert user.is_staff is False and user.is_superuser is False

    def test_role_unchanged_but_saved(self):
        """Test that saving without changing role keeps flags consistent"""
        admin = AdminFactory(
            email="admin_unchanged@test.com", username="admin_unchanged"
        )
        assert admin.is_staff is True and admin.is_superuser is True

        admin.first_name = "NewName"
        admin.save()

        admin.refresh_from_db()
        assert admin.role == User.Role.ADMIN
        assert admin.is_staff is True and admin.is_superuser is True


@pytest.mark.django_db
class TestSyncFlagsProtection:
    """Test that flags cannot be manually set without role validation"""

    def test_cannot_set_is_staff_without_admin_role(self):
        """Test that setting is_staff=True for non-admin gets cleared on save()"""
        student = StudentFactory(
            email="student_staff@test.com", username="student_staff"
        )

        student.is_staff = True
        student.save()

        student.refresh_from_db()
        assert student.role == User.Role.STUDENT
        assert student.is_staff is False

    def test_cannot_set_is_superuser_without_admin_role(self):
        """Test that setting is_superuser=True for non-admin gets cleared on save()"""
        student = StudentFactory(
            email="student_super@test.com", username="student_super"
        )

        student.is_superuser = True
        student.save()

        student.refresh_from_db()
        assert student.role == User.Role.STUDENT
        assert student.is_superuser is False

    def test_cannot_set_both_flags_without_admin_role(self):
        """Test that manually setting both flags for non-admin gets cleared on save()"""
        teacher = TeacherFactory(
            email="teacher_both_flags@test.com", username="teacher_both_flags"
        )

        teacher.is_staff = True
        teacher.is_superuser = True
        teacher.save()

        teacher.refresh_from_db()
        assert teacher.role == User.Role.TEACHER
        assert teacher.is_staff is False
        assert teacher.is_superuser is False

    def test_admin_role_overrides_false_flags(self):
        """Test that admin role ensures flags are True even if manually set False"""
        admin = AdminFactory(
            email="admin_override_false@test.com", username="admin_override_false"
        )
        assert admin.is_staff is True and admin.is_superuser is True

        admin.is_staff = False
        admin.is_superuser = False
        admin.save()

        admin.refresh_from_db()
        assert admin.role == User.Role.ADMIN
        assert admin.is_staff is True
        assert admin.is_superuser is True

    def test_partial_flag_mismatch_fixed_on_save(self):
        """Test that if only one flag is set incorrectly, save() fixes both"""
        user = StudentFactory(
            email="student_partial@test.com", username="student_partial"
        )

        user.is_staff = True
        user.is_superuser = False
        user.save()

        user.refresh_from_db()
        assert user.is_staff is False
        assert user.is_superuser is False

    def test_teacher_with_flags_set_gets_cleared(self):
        """Test teacher role clears incorrectly set flags"""
        user = User.objects.create_user(
            username="teacher_flags",
            email="teacher_flags@test.com",
            password="testpass123!",
            role=User.Role.TEACHER,
            is_staff=True,
            is_superuser=True,
        )

        user.refresh_from_db()
        assert user.role == User.Role.TEACHER
        assert user.is_staff is False
        assert user.is_superuser is False


@pytest.mark.django_db
class TestSyncFlagsConsistency:
    """Test that role and flags remain consistent across operations"""

    def test_refresh_from_db_shows_correct_flags(self):
        """Test that refresh_from_db() always shows flags in sync with role"""
        admin = AdminFactory(email="admin_refresh@test.com", username="admin_refresh")
        student = StudentFactory(
            email="student_refresh@test.com", username="student_refresh"
        )

        admin.refresh_from_db()
        student.refresh_from_db()

        assert admin.is_staff is True and admin.is_superuser is True
        assert student.is_staff is False and student.is_superuser is False

    def test_flags_consistent_after_save(self):
        """Test that flags are consistent immediately after save()"""
        user = StudentFactory(
            email="student_consistent@test.com", username="student_consistent"
        )

        user.role = User.Role.ADMIN
        user.save()

        assert user.is_staff is True
        assert user.is_superuser is True
        assert user.role == User.Role.ADMIN

    def test_database_consistency_admin(self):
        """Test that database record for admin is consistent"""
        admin = AdminFactory(email="admin_db@test.com", username="admin_db")
        admin_id = admin.id

        from_db = User.objects.get(id=admin_id)
        assert from_db.role == User.Role.ADMIN
        assert from_db.is_staff is True
        assert from_db.is_superuser is True

    def test_database_consistency_student(self):
        """Test that database record for student is consistent"""
        student = StudentFactory(email="student_db@test.com", username="student_db")
        student_id = student.id

        from_db = User.objects.get(id=student_id)
        assert from_db.role == User.Role.STUDENT
        assert from_db.is_staff is False
        assert from_db.is_superuser is False

    def test_sync_works_when_only_role_changed(self):
        """Test that sync works even when only role is changed"""
        student = StudentFactory(
            email="student_role_only@test.com", username="student_role_only"
        )
        student.role = User.Role.ADMIN
        student.save()
        student.refresh_from_db()
        assert student.is_staff is True
        assert student.is_superuser is True

    def test_no_race_condition_on_concurrent_saves(self):
        """Test that sync works correctly with multiple save calls"""
        user = StudentFactory(
            email="student_concurrent@test.com", username="student_concurrent"
        )

        user.role = User.Role.ADMIN
        user.save()
        assert user.is_staff is True and user.is_superuser is True

        user.role = User.Role.TEACHER
        user.save()
        assert user.is_staff is False and user.is_superuser is False

        user.refresh_from_db()
        assert user.role == User.Role.TEACHER
        assert user.is_staff is False and user.is_superuser is False

    def test_consistency_after_multiple_updates(self):
        """Test flag consistency is maintained through multiple updates"""
        user = StudentFactory(email="student_multi@test.com", username="student_multi")

        role_sequence = [
            User.Role.ADMIN,
            User.Role.TEACHER,
            User.Role.ADMIN,
            User.Role.TUTOR,
            User.Role.ADMIN,
        ]

        for role in role_sequence:
            user.role = role
            user.save()
            user.refresh_from_db()

            if role == User.Role.ADMIN:
                assert user.is_staff is True
                assert user.is_superuser is True
            else:
                assert user.is_staff is False
                assert user.is_superuser is False


@pytest.mark.django_db
class TestSyncFlagsBulkOperations:
    """Test flag synchronization with bulk operations"""

    def test_bulk_create_does_not_call_save(self):
        """Test that bulk_create() bypasses save() and doesn't sync flags"""
        users = [
            User(
                username="bulk_admin_notsync",
                email="bulk_admin_notsync@test.com",
                password="testpass123!",
                role=User.Role.ADMIN,
            ),
        ]

        User.objects.bulk_create(users)
        admin = User.objects.get(username="bulk_admin_notsync")

        assert admin.role == User.Role.ADMIN
        assert admin.is_staff is False

    def test_bulk_create_student_users_no_profile(self):
        """Test bulk_create with student users (no profile created via bulk)"""
        students = [
            User(
                username=f"bulk_student_many_{i}",
                email=f"bulk_student_many_{i}@test.com",
                password="testpass123!",
                role=User.Role.STUDENT,
            )
            for i in range(3)
        ]

        User.objects.bulk_create(students)

        for i in range(3):
            student = User.objects.get(username=f"bulk_student_many_{i}")
            assert student.is_staff is False
            assert student.is_superuser is False

    def test_bulk_update_does_not_sync_flags_automatically(self):
        """Test that bulk_update() bypasses save() and doesn't sync flags"""
        student = StudentFactory(email="bulk_bypass@test.com", username="bulk_bypass")

        User.objects.filter(id=student.id).update(
            role=User.Role.ADMIN, is_staff=False, is_superuser=False
        )

        student.refresh_from_db()
        assert student.role == User.Role.ADMIN
        assert student.is_staff is False
        assert student.is_superuser is False

    def test_bulk_create_then_save_syncs_flags(self):
        """Test that after bulk_create, individual save() syncs flags"""
        user = User(
            username="bulk_then_save",
            email="bulk_then_save@test.com",
            password="testpass123!",
            role=User.Role.ADMIN,
        )
        User.objects.bulk_create([user])

        user_from_db = User.objects.get(username="bulk_then_save")
        user_from_db.first_name = "UpdatedName"
        user_from_db.save()

        user_from_db.refresh_from_db()
        assert user_from_db.is_staff is True
        assert user_from_db.is_superuser is True

    def test_individual_saves_after_bulk_update_sync_flags(self):
        """Test that individual save() after bulk_update() syncs flags"""
        admin = AdminFactory(
            email="admin_bulk_then_save@test.com", username="admin_bulk_then_save"
        )
        admin_id = admin.id

        User.objects.filter(id=admin_id).update(
            role=User.Role.STUDENT, is_staff=True, is_superuser=True
        )

        admin_from_db = User.objects.get(id=admin_id)
        admin_from_db.first_name = "ChangedName"
        admin_from_db.save()

        admin_from_db.refresh_from_db()
        assert admin_from_db.role == User.Role.STUDENT
        assert admin_from_db.is_staff is False
        assert admin_from_db.is_superuser is False


@pytest.mark.django_db
class TestSyncFlagsEdgeCases:
    """Test edge cases and complex scenarios"""

    def test_empty_role_defaults_to_student(self):
        """Test that empty role defaults to student (with False flags)"""
        user = User.objects.create_user(
            username="empty_role",
            email="empty_role@test.com",
            password="testpass123!",
        )

        user.refresh_from_db()
        assert user.role == User.Role.STUDENT
        assert user.is_staff is False
        assert user.is_superuser is False

    def test_admin_with_is_active_false(self):
        """Test that admin role maintains flags even with is_active=False"""
        admin = AdminFactory(
            email="admin_inactive@test.com", username="admin_inactive", is_active=False
        )

        assert admin.role == User.Role.ADMIN
        assert admin.is_staff is True
        assert admin.is_superuser is True

    def test_flags_sync_with_is_verified_changes(self):
        """Test that changing is_verified doesn't affect flag sync"""
        student = StudentFactory(
            email="student_verified@test.com",
            username="student_verified",
            is_verified=False,
        )
        assert student.is_staff is False

        student.is_verified = True
        student.save()

        student.refresh_from_db()
        assert student.is_staff is False
        assert student.is_superuser is False

    def test_flags_sync_with_avatar_changes(self):
        """Test that changing avatar doesn't affect flag sync"""
        admin = AdminFactory(email="admin_avatar@test.com", username="admin_avatar")
        assert admin.is_staff is True

        admin.avatar = None
        admin.save()

        admin.refresh_from_db()
        assert admin.is_staff is True
        assert admin.is_superuser is True

    def test_admin_role_immutability_of_flags(self):
        """Test that admin role prevents flag manipulation"""
        admin = AdminFactory(
            email="admin_immutable@test.com", username="admin_immutable"
        )

        admin.is_staff = False
        admin.is_superuser = False
        admin.first_name = "Changed"
        admin.save()

        admin.refresh_from_db()
        assert admin.first_name == "Changed"
        assert admin.is_staff is True
        assert admin.is_superuser is True

    def test_non_admin_role_forces_flag_false(self):
        """Test that non-admin roles force flags to False"""
        roles = [
            User.Role.STUDENT,
            User.Role.TEACHER,
            User.Role.TUTOR,
            User.Role.PARENT,
        ]

        for role in roles:
            user = User.objects.create_user(
                username=f"force_false_{role}",
                email=f"force_false_{role}@test.com",
                password="testpass123!",
                role=role,
                is_staff=True,
                is_superuser=True,
            )

            user.refresh_from_db()
            assert user.is_staff is False, f"Role {role} should have is_staff=False"
            assert (
                user.is_superuser is False
            ), f"Role {role} should have is_superuser=False"

    def test_rapid_role_changes_maintain_consistency(self):
        """Test that rapid role changes maintain flag consistency"""
        user = StudentFactory(email="student_rapid@test.com", username="student_rapid")

        changes = [
            (User.Role.ADMIN, True, True),
            (User.Role.STUDENT, False, False),
            (User.Role.ADMIN, True, True),
            (User.Role.TEACHER, False, False),
            (User.Role.ADMIN, True, True),
        ]

        for role, expected_staff, expected_super in changes:
            user.role = role
            user.save()

            assert user.is_staff == expected_staff
            assert user.is_superuser == expected_super

        user.refresh_from_db()
        assert user.role == User.Role.ADMIN
        assert user.is_staff is True
        assert user.is_superuser is True

    def test_admin_remains_admin_after_multiple_saves(self):
        """Test that admin role persists and maintains flags after many saves"""
        admin = AdminFactory(
            email="admin_persistence@test.com", username="admin_persistence"
        )

        for i in range(10):
            admin.first_name = f"Change{i}"
            admin.save()

        admin.refresh_from_db()
        assert admin.role == User.Role.ADMIN
        assert admin.is_staff is True
        assert admin.is_superuser is True

    def test_all_roles_with_all_field_combinations(self):
        """Test that flag sync works with various field combinations"""
        test_data = [
            (User.Role.ADMIN, AdminFactory, "admin_all_fields"),
            (User.Role.STUDENT, StudentFactory, "student_all_fields"),
            (User.Role.TEACHER, TeacherFactory, "teacher_all_fields"),
            (User.Role.TUTOR, TutorFactory, "tutor_all_fields"),
            (User.Role.PARENT, ParentFactory, "parent_all_fields"),
        ]

        for role_val, factory, username in test_data:
            user = factory(username=username)

            user.is_active = False
            user.is_verified = True
            user.phone = "+19999999999"
            user.save()

            user.refresh_from_db()

            if role_val == User.Role.ADMIN:
                assert user.is_staff is True
                assert user.is_superuser is True
            else:
                assert user.is_staff is False
                assert user.is_superuser is False
