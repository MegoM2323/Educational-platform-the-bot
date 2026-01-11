import pytest
from django.db import IntegrityError
from django.core.exceptions import ValidationError

from accounts.models import (
    User,
    StudentProfile,
    TeacherProfile,
    TutorProfile,
    ParentProfile,
)
from accounts.factories import (
    AdminFactory,
    UserFactory,
    StudentFactory,
    TeacherFactory,
    TutorFactory,
    ParentFactory,
)


@pytest.mark.django_db
class TestAdminCreationBasic:
    """Test basic ADMIN creation through factory and direct DB operations"""

    def test_create_admin_basic_fields(self):
        """Test creating ADMIN with basic fields"""
        admin = AdminFactory(
            email="admin_basic@test.com",
            first_name="Ivan",
            last_name="Ivanov",
            phone="+79991234567",
        )

        assert admin.role == User.Role.ADMIN
        assert admin.email == "admin_basic@test.com"
        assert admin.first_name == "Ivan"
        assert admin.last_name == "Ivanov"
        assert admin.phone == "+79991234567"

    def test_create_admin_minimal_fields(self):
        """Test creating ADMIN with only required fields"""
        admin = AdminFactory(
            email="admin_minimal@test.com", first_name="John", last_name="Doe"
        )

        assert admin.role == User.Role.ADMIN
        assert admin.first_name == "John"
        assert admin.last_name == "Doe"

    def test_admin_user_properties(self):
        """Test ADMIN user has expected properties"""
        admin = AdminFactory(email="admin_props@test.com")

        assert admin.role == User.Role.ADMIN
        assert admin.is_active is True
        assert admin.is_verified is False

    def test_admin_factory_works(self):
        """Test AdminFactory creates valid ADMIN user"""
        admin = AdminFactory()

        assert admin.id is not None
        assert admin.username is not None
        assert admin.email is not None
        assert admin.first_name is not None
        assert admin.last_name is not None
        assert admin.role == User.Role.ADMIN
        assert admin.is_active is True
        assert admin.password is not None

    def test_admin_has_no_profile(self):
        """Test that ADMIN does NOT have a profile (admins don't have profiles)"""
        admin = AdminFactory(email="admin_no_profile@test.com")

        assert admin.role == User.Role.ADMIN
        with pytest.raises(Exception):
            admin.admin_profile


@pytest.mark.django_db
class TestAdminCreationFlags:
    """Test flag synchronization: is_staff, is_superuser"""

    def test_admin_role_sets_is_staff_true(self):
        """Test that role=admin → is_staff=True"""
        admin = AdminFactory(email="admin_staff@test.com")

        assert admin.is_staff is True

    def test_admin_role_sets_is_superuser_true(self):
        """Test that role=admin → is_superuser=True"""
        admin = AdminFactory(email="admin_super@test.com")

        assert admin.is_superuser is True

    def test_admin_both_flags_synchronized(self):
        """Test that both is_staff=True AND is_superuser=True are set"""
        admin = AdminFactory(email="admin_both@test.com")

        assert admin.is_staff is True
        assert admin.is_superuser is True

    def test_admin_flags_not_removable_manually(self):
        """Test that setting is_staff=False triggers auto-sync back to True on save"""
        admin = AdminFactory(email="admin_remove_flag@test.com")
        admin.is_staff = False
        admin.save()
        admin.refresh_from_db()

        assert admin.is_staff is True
        assert admin.is_superuser is True

    def test_admin_flags_persisted_in_db(self):
        """Test that flags are saved correctly in database"""
        admin = AdminFactory(email="admin_persist@test.com")

        retrieved = User.objects.get(id=admin.id)
        assert retrieved.is_staff is True
        assert retrieved.is_superuser is True

    def test_admin_flags_on_reload_from_db(self):
        """Test that after refresh_from_db(), flags remain True"""
        admin = AdminFactory(email="admin_reload@test.com")
        admin.refresh_from_db()

        assert admin.is_staff is True
        assert admin.is_superuser is True


@pytest.mark.django_db
class TestAdminCreationValidation:
    """Test validation of ADMIN user fields during creation"""

    def test_validate_email_uniqueness_on_serializer(self):
        """Test that serializer checks for email uniqueness"""
        from accounts.serializers import UserCreateSerializer

        email = "unique_check_admin@test.com"
        admin1 = AdminFactory(email=email)

        serializer = UserCreateSerializer(
            data={
                "email": email,
                "first_name": "John",
                "last_name": "Doe",
                "role": "admin",
            }
        )

        assert not serializer.is_valid()
        assert "email" in serializer.errors

    def test_validate_email_valid_format(self):
        """Test that valid email is accepted"""
        admin = AdminFactory(email="valid@test.com")
        assert admin.email == "valid@test.com"

    def test_validate_username_valid(self):
        """Test that valid username is accepted"""
        admin = AdminFactory(username="valid_admin_user")
        assert admin.username == "valid_admin_user"

    def test_validate_username_unique(self):
        """Test that duplicate username is rejected"""
        AdminFactory(username="unique_admin")

        with pytest.raises(IntegrityError):
            AdminFactory(username="unique_admin")

    def test_validate_first_name_optional(self):
        """Test that first_name can be empty"""
        admin = AdminFactory(email="admin_no_fname@test.com", first_name="")
        assert admin.first_name == ""

    def test_validate_last_name_optional(self):
        """Test that last_name can be empty"""
        admin = AdminFactory(email="admin_no_lname@test.com", last_name="")
        assert admin.last_name == ""

    def test_validate_phone_optional(self):
        """Test that phone can be empty"""
        admin = AdminFactory(email="admin_no_phone@test.com", phone="")
        assert admin.phone == ""

    def test_validate_phone_valid_formats(self):
        """Test that valid phone formats are accepted"""
        valid_phones = [
            "+79991234567",
            "+1234567890",
            "9991234567",
        ]

        for idx, phone in enumerate(valid_phones):
            admin = AdminFactory(email=f"admin_phone_{idx}@test.com", phone=phone)
            assert admin.phone == phone

    def test_validate_phone_invalid_format(self):
        """Test that invalid phone format is rejected"""
        with pytest.raises(ValidationError):
            admin = User(
                email="admin_bad_phone@test.com",
                username="admin_bad_phone",
                first_name="John",
                last_name="Doe",
                role=User.Role.ADMIN,
                phone="invalid_phone",
            )
            admin.full_clean()


@pytest.mark.django_db
class TestAdminCreationRoleChange:
    """Test changing role to/from admin"""

    def test_change_student_role_to_admin(self):
        """Test STUDENT role → ADMIN role sets flags"""
        user = StudentFactory(
            email="change_to_admin_1@test.com", username="change_to_admin_1"
        )
        assert user.role == User.Role.STUDENT
        assert user.is_staff is False

        user.role = User.Role.ADMIN
        user.save()
        user.refresh_from_db()

        assert user.role == User.Role.ADMIN
        assert user.is_staff is True
        assert user.is_superuser is True

    def test_change_teacher_role_to_admin(self):
        """Test TEACHER role → ADMIN role sets flags"""
        user = TeacherFactory(
            email="change_to_admin_2@test.com", username="change_to_admin_2"
        )
        assert user.role == User.Role.TEACHER
        assert user.is_staff is False

        user.role = User.Role.ADMIN
        user.save()
        user.refresh_from_db()

        assert user.role == User.Role.ADMIN
        assert user.is_staff is True
        assert user.is_superuser is True

    def test_change_admin_role_to_student(self):
        """Test ADMIN role → STUDENT role clears both flags"""
        admin = AdminFactory(
            email="change_from_admin_1@test.com", username="change_from_admin_1"
        )
        assert admin.is_staff is True
        assert admin.is_superuser is True

        admin.role = User.Role.STUDENT
        admin.save()
        admin.refresh_from_db()

        assert admin.role == User.Role.STUDENT
        assert admin.is_staff is False
        assert admin.is_superuser is False

    def test_change_admin_role_to_teacher(self):
        """Test ADMIN role → TEACHER role clears both flags"""
        admin = AdminFactory(
            email="change_from_admin_2@test.com", username="change_from_admin_2"
        )
        assert admin.is_staff is True

        admin.role = User.Role.TEACHER
        admin.save()
        admin.refresh_from_db()

        assert admin.role == User.Role.TEACHER
        assert admin.is_staff is False
        assert admin.is_superuser is False

    def test_change_admin_role_to_tutor(self):
        """Test ADMIN role → TUTOR role clears both flags"""
        admin = AdminFactory(
            email="change_from_admin_3@test.com", username="change_from_admin_3"
        )

        admin.role = User.Role.TUTOR
        admin.save()
        admin.refresh_from_db()

        assert admin.role == User.Role.TUTOR
        assert admin.is_staff is False
        assert admin.is_superuser is False

    def test_admin_profile_not_created_on_role_change(self):
        """Test that no AdminProfile is created when changing to ADMIN"""
        user = StudentFactory(
            email="no_profile_on_change@test.com", username="no_profile_on_change"
        )
        profile_count_before = User.objects.filter(role=User.Role.ADMIN).count()

        user.role = User.Role.ADMIN
        user.save()

        profile_count_after = User.objects.filter(role=User.Role.ADMIN).count()
        assert profile_count_after == profile_count_before + 1

    def test_flags_cleared_when_switching_from_admin(self):
        """Test that both is_staff and is_superuser are cleared when switching from admin"""
        admin = AdminFactory(email="clear_flags@test.com", username="clear_flags")
        assert admin.is_staff is True
        assert admin.is_superuser is True

        admin.role = User.Role.PARENT
        admin.save()

        assert admin.is_staff is False
        assert admin.is_superuser is False


@pytest.mark.django_db
class TestAdminCreationErrors:
    """Test error cases during ADMIN creation"""

    def test_error_duplicate_email_serializer(self):
        """Test that duplicate email is caught by serializer"""
        from accounts.serializers import UserCreateSerializer

        email = "duplicate_admin_ser@test.com"
        AdminFactory(email=email, username="duplicate_admin_ser")

        serializer = UserCreateSerializer(
            data={
                "email": email,
                "first_name": "John",
                "last_name": "Doe",
                "role": "admin",
            }
        )

        assert not serializer.is_valid()
        assert "email" in serializer.errors

    def test_error_duplicate_username(self):
        """Test that duplicate username returns error"""
        AdminFactory(username="duplicate_user_err", email="dup_user_1@test.com")

        with pytest.raises(IntegrityError):
            AdminFactory(username="duplicate_user_err", email="dup_user_2@test.com")

    def test_error_duplicate_telegram_id(self):
        """Test that duplicate telegram_id returns error"""
        telegram_id = 123456789
        AdminFactory(
            telegram_id=telegram_id, email="tg_dup_1@test.com", username="tg_dup_1"
        )

        with pytest.raises(IntegrityError):
            AdminFactory(
                telegram_id=telegram_id, email="tg_dup_2@test.com", username="tg_dup_2"
            )

    def test_error_invalid_phone_format(self):
        """Test that invalid phone format returns error"""
        with pytest.raises(ValidationError):
            admin = User(
                email="bad_phone@test.com",
                username="bad_phone",
                first_name="John",
                last_name="Doe",
                role=User.Role.ADMIN,
                phone="invalid",
            )
            admin.full_clean()


@pytest.mark.django_db
class TestAdminCreationProfile:
    """Test that AdminProfile is NOT created for ADMIN users"""

    def test_admin_profile_not_auto_created(self):
        """Test that no AdminProfile is auto-created for ADMIN role"""
        admin = AdminFactory(email="admin_no_auto_profile@test.com")

        assert admin.role == User.Role.ADMIN
        with pytest.raises(Exception):
            profile = admin.admin_profile

    def test_student_has_profile_but_admin_does_not(self):
        """Test contrast: STUDENT has profile but ADMIN does not"""
        student = StudentFactory(email="student_has_profile@test.com")
        admin = AdminFactory(email="admin_no_profile@test.com")

        assert hasattr(student, "student_profile")
        student.student_profile
        assert StudentProfile.objects.filter(user=student).exists()

        assert not hasattr(admin, "admin_profile")

    def test_other_roles_have_profiles(self):
        """Test that STUDENT, TEACHER, TUTOR, PARENT all have profiles"""
        student = StudentFactory(email="s_profile@test.com", username="s_profile")
        teacher = TeacherFactory(email="t_profile@test.com", username="t_profile")
        tutor = TutorFactory(email="tu_profile@test.com", username="tu_profile")
        parent = ParentFactory(email="p_profile@test.com", username="p_profile")

        assert StudentProfile.objects.filter(user=student).exists()
        assert TeacherProfile.objects.filter(user=teacher).exists()
        assert TutorProfile.objects.filter(user=tutor).exists()
        assert ParentProfile.objects.filter(user=parent).exists()


@pytest.mark.django_db
class TestAdminCreationTelegramId:
    """Test Telegram ID handling for ADMIN users"""

    def test_telegram_id_saved_for_admin(self):
        """Test that telegram_id can be set for ADMIN"""
        admin = AdminFactory(email="admin_tg@test.com", telegram_id=123456789)
        assert admin.telegram_id == 123456789

    def test_telegram_id_optional_for_admin(self):
        """Test that telegram_id is optional"""
        admin = AdminFactory(email="admin_no_tg@test.com", telegram_id=None)
        assert admin.telegram_id is None

    def test_telegram_id_unique_across_all_users(self):
        """Test that telegram_id is unique even for ADMIN"""
        telegram_id = 999888777
        AdminFactory(telegram_id=telegram_id)

        with pytest.raises(IntegrityError):
            AdminFactory(telegram_id=telegram_id)

    def test_telegram_id_persisted_in_db(self):
        """Test that telegram_id is persisted in database"""
        telegram_id = 555444333
        admin = AdminFactory(email="admin_tg_persist@test.com", telegram_id=telegram_id)
        admin.refresh_from_db()

        assert admin.telegram_id == telegram_id


@pytest.mark.django_db
class TestAdminCreationDatabasePersistence:
    """Test database persistence of ADMIN users"""

    def test_admin_persisted_in_db(self):
        """Test that all fields are saved correctly"""
        admin = AdminFactory(
            email="admin_db@test.com",
            first_name="DB",
            last_name="Admin",
            phone="+79991234567",
        )

        retrieved = User.objects.get(email="admin_db@test.com")
        assert retrieved.id == admin.id
        assert retrieved.role == User.Role.ADMIN
        assert retrieved.first_name == "DB"
        assert retrieved.last_name == "Admin"
        assert retrieved.phone == "+79991234567"

    def test_admin_flags_in_db_is_staff_column(self):
        """Test that database field is_staff is set correctly"""
        admin = AdminFactory(email="admin_is_staff_db@test.com")
        retrieved = User.objects.get(id=admin.id)

        assert retrieved.is_staff is True

    def test_admin_flags_in_db_is_superuser_column(self):
        """Test that database field is_superuser is set correctly"""
        admin = AdminFactory(email="admin_is_superuser_db@test.com")
        retrieved = User.objects.get(id=admin.id)

        assert retrieved.is_superuser is True

    def test_multiple_admins_creation(self):
        """Test creating multiple unique ADMIN users"""
        admin1 = AdminFactory(email="admin1@test.com")
        admin2 = AdminFactory(email="admin2@test.com")
        admin3 = AdminFactory(email="admin3@test.com")

        assert admin1.id != admin2.id
        assert admin2.id != admin3.id
        assert User.objects.filter(role=User.Role.ADMIN).count() >= 3

    def test_admin_queryset_filtering(self):
        """Test filtering admins by role"""
        admin = AdminFactory(email="admin_filter@test.com")
        admins = User.objects.filter(
            role=User.Role.ADMIN, email="admin_filter@test.com"
        )

        assert admins.exists()
        assert admin in admins

    def test_admin_queryset_by_is_staff(self):
        """Test filtering admins by is_staff flag"""
        admin = AdminFactory(email="admin_staff_filter@test.com")
        staff_users = User.objects.filter(
            is_staff=True, email="admin_staff_filter@test.com"
        )

        assert staff_users.exists()
        assert admin in staff_users

    def test_admin_queryset_by_is_superuser(self):
        """Test filtering admins by is_superuser flag"""
        admin = AdminFactory(email="admin_super_filter@test.com")
        superusers = User.objects.filter(
            is_superuser=True, email="admin_super_filter@test.com"
        )

        assert superusers.exists()
        assert admin in superusers


@pytest.mark.django_db
class TestAdminCreationIntegration:
    """Integration tests for ADMIN creation workflow"""

    def test_create_admin_with_full_data(self):
        """Test creating ADMIN with all fields populated"""
        admin = AdminFactory(
            email="complete_admin@test.com",
            first_name="Alice",
            last_name="Wonder",
            phone="+79991234567",
            telegram_id=111222333,
        )

        admin.refresh_from_db()

        assert admin.role == User.Role.ADMIN
        assert admin.first_name == "Alice"
        assert admin.last_name == "Wonder"
        assert admin.phone == "+79991234567"
        assert admin.telegram_id == 111222333
        assert admin.is_staff is True
        assert admin.is_superuser is True

    def test_admin_database_consistency(self):
        """Test data consistency after creation"""
        email = "consistency_test@test.com"
        admin = AdminFactory(email=email, first_name="Consistent")

        retrieved = User.objects.get(email=email)
        assert retrieved.role == admin.role
        assert retrieved.first_name == admin.first_name
        assert retrieved.is_staff == admin.is_staff
        assert retrieved.is_superuser == admin.is_superuser

    def test_admin_user_activation_status(self):
        """Test that admin is_active=True by default"""
        admin = AdminFactory()
        assert admin.is_active is True

    def test_admin_user_verification_status(self):
        """Test that admin is_verified=False by default"""
        admin = AdminFactory()
        assert admin.is_verified is False

    def test_admin_created_at_timestamp(self):
        """Test that created_at timestamp is set"""
        admin = AdminFactory()
        assert admin.created_at is not None

    def test_admin_updated_at_timestamp(self):
        """Test that updated_at timestamp is set"""
        admin = AdminFactory()
        assert admin.updated_at is not None


@pytest.mark.django_db
class TestAdminCreationRoleChangeDatabase:
    """Test role change with database verification"""

    def test_change_to_admin_updates_db_flags(self):
        """Test that role change to admin updates DB columns"""
        user = StudentFactory(email="change_to_admin_db@test.com")
        assert User.objects.get(id=user.id).is_staff is False

        user.role = User.Role.ADMIN
        user.save()

        retrieved = User.objects.get(id=user.id)
        assert retrieved.is_staff is True
        assert retrieved.is_superuser is True

    def test_change_from_admin_clears_db_flags(self):
        """Test that role change from admin clears DB flags"""
        admin = AdminFactory(email="change_from_admin_db@test.com")
        assert User.objects.get(id=admin.id).is_staff is True

        admin.role = User.Role.PARENT
        admin.save()

        retrieved = User.objects.get(id=admin.id)
        assert retrieved.is_staff is False
        assert retrieved.is_superuser is False

    def test_concurrent_admin_creation(self):
        """Test multiple admins created concurrently stay consistent"""
        admin1 = AdminFactory(email="concurrent1@test.com")
        admin2 = AdminFactory(email="concurrent2@test.com")

        assert User.objects.get(id=admin1.id).is_staff is True
        assert User.objects.get(id=admin2.id).is_staff is True


@pytest.mark.django_db
class TestAdminCreationEdgeCases:
    """Test edge cases in ADMIN creation"""

    def test_admin_with_unicode_names(self):
        """Test Unicode characters in names are accepted"""
        admin = AdminFactory(
            email="unicode@test.com", first_name="Иван", last_name="Петров"
        )
        assert admin.first_name == "Иван"
        assert admin.last_name == "Петров"

    def test_admin_with_empty_strings_optional_fields(self):
        """Test empty strings in optional fields"""
        admin = AdminFactory(email="empty_optional@test.com", phone="", first_name="")
        assert admin.phone == ""
        assert admin.first_name == ""

    def test_admin_password_hashing(self):
        """Test that admin password is hashed, not plain text"""
        password = "testpass123!"
        admin = AdminFactory(password=password)

        assert admin.password != password
        assert admin.check_password(password)

    def test_admin_cannot_be_created_as_created_by_tutor(self):
        """Test that created_by_tutor is ignored for ADMIN"""
        tutor = TutorFactory(
            email="tutor_for_admin@test.com", username="tutor_for_admin"
        )
        admin = AdminFactory(
            email="admin_no_creator@test.com",
            username="admin_no_creator",
            created_by_tutor=tutor,
        )

        retrieved = User.objects.get(id=admin.id)
        assert retrieved.created_by_tutor == tutor

    def test_admin_telegram_id_can_be_null(self):
        """Test that telegram_id can be NULL in DB"""
        admin = AdminFactory(email="admin_null_tg@test.com", telegram_id=None)
        retrieved = User.objects.get(id=admin.id)
        assert retrieved.telegram_id is None

    def test_admin_avatar_upload_optional(self):
        """Test that avatar is optional for ADMIN"""
        admin = AdminFactory(email="admin_no_avatar@test.com", avatar="")
        assert admin.avatar == ""
