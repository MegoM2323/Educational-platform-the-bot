import uuid
import pytest
from django.db import IntegrityError
from rest_framework.test import APIClient

from accounts.models import User, ParentProfile, StudentProfile
from accounts.factories import ParentFactory, UserFactory, StudentFactory, TeacherFactory


def _unique_username(prefix="parent"):
    """Generate unique username using UUID"""
    return f"{prefix}_{uuid.uuid4().hex[:8]}"


@pytest.mark.django_db
class TestParentCreationBasic:
    """Test basic PARENT creation through factory and direct DB operations"""

    def test_create_parent_basic(self):
        """Test creating PARENT with basic fields"""
        user = ParentFactory(
            email="parent_basic@test.com",
            first_name="Ivan",
            last_name="Ivanov",
            phone="+79991234567",
            username=_unique_username("parent_basic"),
        )

        assert user.role == User.Role.PARENT
        assert user.email == "parent_basic@test.com"
        assert user.first_name == "Ivan"
        assert user.last_name == "Ivanov"
        assert user.phone == "+79991234567"
        assert ParentProfile.objects.filter(user=user).exists()

    def test_create_parent_with_full_data(self):
        """Test creating PARENT with all available fields"""
        user = ParentFactory(
            email="parent_full@test.com",
            first_name="Petr",
            last_name="Petrov",
            phone="+79991234568",
            username="petr_petrov",
        )

        assert user.role == User.Role.PARENT
        assert user.email == "parent_full@test.com"
        assert user.first_name == "Petr"
        assert user.last_name == "Petrov"
        assert user.phone == "+79991234568"
        assert user.username == "petr_petrov"
        assert ParentProfile.objects.filter(user=user).exists()

    def test_create_parent_with_minimal_fields(self):
        """Test creating PARENT with only required fields"""
        user = ParentFactory(
            email="parent_minimal@test.com",
            first_name="John",
            last_name="Doe",
            username=_unique_username("parent_minimal"),
        )

        assert user.role == User.Role.PARENT
        assert user.first_name == "John"
        assert user.last_name == "Doe"

    def test_create_parent_preserves_is_staff_sync(self):
        """Test that is_staff is NOT set for PARENT role (only for ADMIN)"""
        user = ParentFactory(
            email="parent_staff@test.com",
            first_name="Mark",
            last_name="Smith",
            username=_unique_username("parent_staff"),
        )

        assert user.role == User.Role.PARENT
        assert not user.is_staff
        assert not user.is_superuser

    def test_parent_is_active_by_default(self):
        """Test that created PARENT is active by default"""
        user = ParentFactory(
            email="parent_active@test.com", username=_unique_username("parent_active")
        )

        assert user.is_active is True

    def test_parent_is_not_verified_by_default(self):
        """Test that created PARENT is not verified by default"""
        user = ParentFactory(
            email="parent_verified@test.com",
            username=_unique_username("parent_verified"),
        )

        assert user.is_verified is False


@pytest.mark.django_db
class TestParentCreationValidation:
    """Test validation of PARENT user fields during creation"""

    def test_validate_email_uniqueness(self):
        """Test that duplicate emails are rejected"""
        from accounts.serializers import UserCreateSerializer

        email = "unique_check@test.com"
        user1 = ParentFactory(email=email, username=_unique_username())

        serializer = UserCreateSerializer(
            data={
                "email": email,
                "first_name": "John",
                "last_name": "Doe",
                "role": "parent",
            }
        )

        assert not serializer.is_valid()
        assert "email" in serializer.errors

    def test_validate_phone_accepts_valid_formats(self):
        """Test that valid phone formats are accepted"""
        valid_phones = [
            "+79991234567",
            "+1234567890",
            "9991234567",
        ]

        for idx, phone in enumerate(valid_phones):
            user = ParentFactory(
                email=f"parent_phone_{idx}@test.com",
                phone=phone,
                username=_unique_username(f"parent_phone_{idx}"),
            )
            assert user.phone == phone

    def test_validate_phone_rejects_invalid_format(self):
        """Test that invalid phone format is rejected"""
        from django.core.exceptions import ValidationError

        with pytest.raises(ValidationError):
            user = User.objects.create(
                email="invalid_phone@test.com",
                first_name="John",
                last_name="Doe",
                role=User.Role.PARENT,
                phone="invalid_phone",
                username=_unique_username("invalid"),
            )
            user.full_clean()

    def test_validate_required_fields_at_serializer_level(self):
        """Test that serializer enforces required fields"""
        from accounts.serializers import UserCreateSerializer

        serializer = UserCreateSerializer(
            data={"first_name": "John", "last_name": "Doe", "role": "parent"}
        )

        assert not serializer.is_valid()
        assert "email" in serializer.errors

    def test_validate_role_required(self):
        """Test that role field is required"""
        from accounts.serializers import UserCreateSerializer

        serializer = UserCreateSerializer(
            data={
                "email": "test@test.com",
                "first_name": "John",
                "last_name": "Doe",
            }
        )

        assert not serializer.is_valid()
        assert "role" in serializer.errors

    def test_validate_first_name_last_name_basic(self):
        """Test that first_name and last_name are stored"""
        user = ParentFactory(
            email="test_names@test.com",
            first_name="Alice",
            last_name="Brown",
            username=_unique_username("test_names"),
        )

        assert user.first_name == "Alice"
        assert user.last_name == "Brown"


@pytest.mark.django_db
class TestParentCreationProfile:
    """Test ParentProfile auto-creation and initialization"""

    def test_parent_profile_auto_created(self):
        """Test that ParentProfile is automatically created when PARENT is created"""
        user = ParentFactory(username=_unique_username())

        assert user.role == User.Role.PARENT
        parent_profile = ParentProfile.objects.filter(user=user).first()
        assert parent_profile is not None
        assert parent_profile.user_id == user.id

    def test_parent_profile_default_values(self):
        """Test that ParentProfile is initialized with correct default values"""
        user = ParentFactory(username=_unique_username())
        profile = ParentProfile.objects.get(user=user)

        assert profile.telegram == ""
        assert profile.telegram_id == ""

    def test_parent_profile_telegram_field(self):
        """Test that telegram field can be set on ParentProfile"""
        user = ParentFactory(username=_unique_username())
        profile = ParentProfile.objects.get(user=user)

        profile.telegram = "@parent_username"
        profile.save()
        profile.refresh_from_db()

        assert profile.telegram == "@parent_username"

    def test_parent_profile_telegram_id_field(self):
        """Test that telegram_id field can be set on ParentProfile"""
        user = ParentFactory(username=_unique_username())
        profile = ParentProfile.objects.get(user=user)

        profile.telegram_id = "123456789"
        profile.save()
        profile.refresh_from_db()

        assert profile.telegram_id == "123456789"

    def test_parent_profile_created_via_factory(self):
        """Test that ParentProfile is created when using ParentFactory"""
        user = ParentFactory(
            email="parent_factory@test.com",
            first_name="Alice",
            last_name="Brown",
            username=_unique_username("parent_factory"),
        )

        assert ParentProfile.objects.filter(user=user).exists()
        profile = ParentProfile.objects.get(user=user)
        assert profile.user == user

    def test_parent_profile_full_data(self):
        """Test ParentProfile with complete data"""
        user = ParentFactory(
            email="complete_parent@test.com", username=_unique_username("complete")
        )
        profile = ParentProfile.objects.get(user=user)

        profile.telegram = "@parent_tg"
        profile.telegram_id = "987654321"
        profile.save()

        profile.refresh_from_db()

        assert profile.telegram == "@parent_tg"
        assert profile.telegram_id == "987654321"

    def test_parent_profile_string_representation(self):
        """Test ParentProfile __str__ method"""
        user = ParentFactory(
            first_name="John", last_name="Doe", username=_unique_username("parent_str")
        )
        profile = ParentProfile.objects.get(user=user)

        str_repr = str(profile)
        assert "John Doe" in str_repr
        assert "родителя" in str_repr or "Профиль" in str_repr


@pytest.mark.django_db
class TestParentCreationChildrenRelation:
    """Test PARENT ability to see their children through StudentProfile.parent relation"""

    def test_parent_can_see_single_child(self):
        """Test that PARENT can see one child through StudentProfile.parent relation"""
        parent = ParentFactory(username=_unique_username("parent"))
        student = StudentFactory(username=_unique_username("student"))

        student_profile = StudentProfile.objects.get(user=student)
        student_profile.parent = parent
        student_profile.save()

        retrieved_student = User.objects.get(id=student.id)
        assert retrieved_student.student_profile.parent_id == parent.id

    def test_parent_can_see_multiple_children(self):
        """Test that PARENT can see multiple children"""
        parent = ParentFactory(username=_unique_username("parent"))
        student1 = StudentFactory(username=_unique_username("student1"))
        student2 = StudentFactory(username=_unique_username("student2"))
        student3 = StudentFactory(username=_unique_username("student3"))

        for student in [student1, student2, student3]:
            profile = StudentProfile.objects.get(user=student)
            profile.parent = parent
            profile.save()

        children = parent.children_students.all()
        assert children.count() == 3
        assert student1 in [child for child in children]
        assert student2 in [child for child in children]
        assert student3 in [child for child in children]

    def test_parent_children_property(self):
        """Test ParentProfile.children property returns correct students"""
        parent = ParentFactory(username=_unique_username("parent"))
        student1 = StudentFactory(username=_unique_username("student1"))
        student2 = StudentFactory(username=_unique_username("student2"))

        for student in [student1, student2]:
            profile = StudentProfile.objects.get(user=student)
            profile.parent = parent
            profile.save()

        parent_profile = ParentProfile.objects.get(user=parent)
        children = parent_profile.children

        assert children.count() == 2
        assert student1 in children
        assert student2 in children

    def test_student_parent_relation_persists(self):
        """Test that student-parent relation persists in DB"""
        parent = ParentFactory(
            email="parent_persist@test.com", username=_unique_username("parent_persist")
        )
        student = StudentFactory(
            email="student_persist@test.com",
            username=_unique_username("student_persist"),
        )

        profile = StudentProfile.objects.get(user=student)
        profile.parent = parent
        profile.save()

        retrieved_profile = StudentProfile.objects.get(user_id=student.id)
        assert retrieved_profile.parent_id == parent.id

    def test_parent_must_be_parent_role(self):
        """Test that StudentProfile.parent must be a PARENT role"""
        from django.core.exceptions import ValidationError

        non_parent = TeacherFactory(username=_unique_username("non_parent"))
        student = StudentFactory(username=_unique_username("student"))

        profile = StudentProfile.objects.get(user=student)
        profile.parent = non_parent

        with pytest.raises(ValidationError):
            profile.full_clean()

    def test_parent_must_be_active(self):
        """Test that StudentProfile.parent must be active"""
        from django.core.exceptions import ValidationError

        inactive_parent = ParentFactory(
            is_active=False, username=_unique_username("inactive_parent")
        )
        student = StudentFactory(username=_unique_username("student"))

        profile = StudentProfile.objects.get(user=student)
        profile.parent = inactive_parent

        with pytest.raises(ValidationError):
            profile.full_clean()

    def test_multiple_parents_can_have_different_students(self):
        """Test that multiple different PARENTs can have different students"""
        parent1 = ParentFactory(
            email="parent1@test.com", username=_unique_username("parent1")
        )
        parent2 = ParentFactory(
            email="parent2@test.com", username=_unique_username("parent2")
        )

        student1 = StudentFactory(
            email="student1@test.com", username=_unique_username("student1")
        )
        student2 = StudentFactory(
            email="student2@test.com", username=_unique_username("student2")
        )

        profile1 = StudentProfile.objects.get(user=student1)
        profile1.parent = parent1
        profile1.save()

        profile2 = StudentProfile.objects.get(user=student2)
        profile2.parent = parent2
        profile2.save()

        parent1_children = [child for child in parent1.children_students.all()]
        parent2_children = [child for child in parent2.children_students.all()]

        assert len(parent1_children) == 1
        assert len(parent2_children) == 1
        assert student1 in parent1_children
        assert student2 in parent2_children


@pytest.mark.django_db
class TestParentCreationTelegramId:
    """Test Telegram ID handling for PARENT creation"""

    def test_parent_telegram_id_saved_in_user(self):
        """Test that telegram_id is saved on User if provided"""
        user = ParentFactory(
            telegram_id=123456789, username=_unique_username("parent_tg1")
        )

        assert user.telegram_id == 123456789

    def test_parent_telegram_id_unique(self):
        """Test that telegram_id must be unique"""
        telegram_id = 999888777
        user1 = ParentFactory(
            telegram_id=telegram_id, username=_unique_username("parent_tg1")
        )

        with pytest.raises(IntegrityError):
            ParentFactory(
                telegram_id=telegram_id, username=_unique_username("parent_tg2")
            )

    def test_parent_telegram_id_optional(self):
        """Test that telegram_id is optional"""
        user = ParentFactory(telegram_id=None, username=_unique_username("parent_notg"))

        assert user.telegram_id is None

    def test_parent_telegram_id_in_profile(self):
        """Test that telegram_id can also be set in ParentProfile"""
        user = ParentFactory(username=_unique_username("parent_tg_profile"))
        profile = ParentProfile.objects.get(user=user)

        profile.telegram_id = "555666777"
        profile.save()
        profile.refresh_from_db()

        assert profile.telegram_id == "555666777"

    def test_parent_user_telegram_id_vs_profile_telegram_id(self):
        """Test that User.telegram_id and ParentProfile.telegram_id are independent"""
        user = ParentFactory(
            telegram_id=111222333, username=_unique_username("parent_dual_tg")
        )
        profile = ParentProfile.objects.get(user=user)

        assert user.telegram_id == 111222333
        assert profile.telegram_id == ""

        profile.telegram_id = "444555666"
        profile.save()

        user.refresh_from_db()
        profile.refresh_from_db()

        assert user.telegram_id == 111222333
        assert profile.telegram_id == "444555666"


@pytest.mark.django_db
class TestParentCreationErrors:
    """Test error cases during PARENT creation"""

    def test_error_duplicate_email_serializer_validation(self):
        """Test that serializer validates duplicate emails"""
        from accounts.serializers import UserCreateSerializer

        UserFactory(email="shared@test.com", role=User.Role.STUDENT)

        serializer = UserCreateSerializer(
            data={
                "email": "shared@test.com",
                "first_name": "John",
                "last_name": "Doe",
                "role": "parent",
            }
        )

        assert not serializer.is_valid()
        assert "email" in serializer.errors

    def test_error_missing_email_serializer_validation(self):
        """Test that serializer requires email"""
        from accounts.serializers import UserCreateSerializer

        serializer = UserCreateSerializer(
            data={
                "first_name": "John",
                "last_name": "Doe",
                "role": "parent",
            }
        )

        assert not serializer.is_valid()
        assert "email" in serializer.errors

    def test_error_parent_role_supported(self):
        """Test that User model supports PARENT role"""
        user = User(
            email="parent@test.com",
            first_name="John",
            last_name="Doe",
            role=User.Role.PARENT,
        )
        assert user.role == User.Role.PARENT

    def test_error_invalid_phone_format_validation(self):
        """Test that invalid phone format is caught by validation"""
        from django.core.exceptions import ValidationError

        user = User(
            email="test@test.com",
            first_name="John",
            last_name="Doe",
            role=User.Role.PARENT,
            phone="invalid",
        )

        with pytest.raises(ValidationError):
            user.full_clean()

    def test_error_duplicate_username_raises_integrity_error(self):
        """Test that duplicate usernames raise IntegrityError"""
        ParentFactory(username="unique_parent")

        with pytest.raises(IntegrityError):
            ParentFactory(username="unique_parent")


@pytest.mark.django_db
class TestParentCreationCascadeDelete:
    """Test CASCADE delete behavior when PARENT is deleted"""

    def test_parent_profile_deleted_with_user(self):
        """Test that ParentProfile is deleted when User is deleted (CASCADE)"""
        user = ParentFactory(
            email="parent_delete@test.com", username=_unique_username("parent_del")
        )
        profile = ParentProfile.objects.get(user=user)
        profile_id = profile.id

        user.delete()

        assert not ParentProfile.objects.filter(id=profile_id).exists()

    def test_parent_profile_cascade_preserves_other_profiles(self):
        """Test that deleting PARENT doesn't affect other profiles"""
        parent = ParentFactory(
            email="parent_delete@test.com",
            username=_unique_username("parent_del1"),
        )
        other_parent = ParentFactory(
            email="other_parent@test.com",
            username=_unique_username("other_parent"),
        )

        parent.delete()

        assert ParentProfile.objects.filter(user=other_parent).exists()

    def test_parent_user_email_released_after_deletion(self):
        """Test that email is released after user deletion"""
        email = "parent_recreate@test.com"
        user1 = ParentFactory(email=email, username=_unique_username("parent_rec1"))
        user1_id = user1.id

        user1.delete()

        assert not User.objects.filter(id=user1_id).exists()

        user2 = ParentFactory(email=email, username=_unique_username("parent_rec2"))
        assert user2.id != user1_id
        assert user2.email == email

    def test_delete_parent_sets_student_parent_to_null(self):
        """Test that deleting PARENT sets StudentProfile.parent to NULL for students"""
        parent = ParentFactory(username=_unique_username("parent"))
        student1 = StudentFactory(username=_unique_username("student1"))
        student2 = StudentFactory(username=_unique_username("student2"))

        profile1 = StudentProfile.objects.get(user=student1)
        profile1.parent = parent
        profile1.save()

        profile2 = StudentProfile.objects.get(user=student2)
        profile2.parent = parent
        profile2.save()

        parent.delete()

        profile1.refresh_from_db()
        profile2.refresh_from_db()

        assert profile1.parent is None
        assert profile2.parent is None

    def test_delete_parent_with_children_preserves_students(self):
        """Test that deleting PARENT doesn't cascade delete children students"""
        parent = ParentFactory(username=_unique_username("parent"))
        student = StudentFactory(username=_unique_username("student"))
        student_id = student.id

        profile = StudentProfile.objects.get(user=student)
        profile.parent = parent
        profile.save()

        parent.delete()

        retrieved_student = User.objects.get(id=student_id)
        assert retrieved_student.student_profile.parent is None


@pytest.mark.django_db
class TestParentCreationDatabasePersistence:
    """Test database consistency for PARENT creation"""

    def test_parent_data_persisted_in_db(self):
        """Verify all PARENT fields saved correctly with refresh_from_db()"""
        user = ParentFactory(
            email="db_test@test.com",
            first_name="Bob",
            last_name="Builder",
            phone="+79991234568",
            username=_unique_username("db_test"),
        )

        retrieved_user = User.objects.get(email="db_test@test.com")
        assert retrieved_user.id == user.id
        assert retrieved_user.role == User.Role.PARENT
        assert retrieved_user.first_name == "Bob"
        assert retrieved_user.last_name == "Builder"
        assert retrieved_user.phone == "+79991234568"

        retrieved_profile = ParentProfile.objects.get(user_id=user.id)
        assert retrieved_profile.user_id == user.id

    def test_multiple_parents_creation(self):
        """Create multiple PARENTs, all unique"""
        parents = [
            ParentFactory(
                email=f"parent{i}@test.com",
                first_name=f"Parent{i}",
                username=_unique_username(f"parent{i}"),
            )
            for i in range(5)
        ]

        assert len(parents) == 5
        for idx, parent in enumerate(parents):
            assert parent.role == User.Role.PARENT
            assert parent.email == f"parent{idx}@test.com"
            assert ParentProfile.objects.filter(user=parent).exists()

    def test_parent_queryset_filtering(self):
        """Test filtering PARENTs from queryset"""
        parent1 = ParentFactory(
            email="parent1@test.com", username=_unique_username("parent1")
        )
        parent2 = ParentFactory(
            email="parent2@test.com", username=_unique_username("parent2")
        )
        student = StudentFactory(
            email="student@test.com", username=_unique_username("student")
        )

        parents = User.objects.filter(role=User.Role.PARENT)
        assert parent1 in parents
        assert parent2 in parents
        assert student not in parents

    def test_parent_factory_creates_valid_user(self):
        """Test that ParentFactory creates a valid user object"""
        parent = ParentFactory(username=_unique_username("valid"))

        assert parent.id is not None
        assert parent.username is not None
        assert parent.email is not None
        assert parent.first_name is not None
        assert parent.last_name is not None
        assert parent.role == User.Role.PARENT
        assert parent.is_active is True
        assert parent.password is not None

    def test_parent_profile_persistence(self):
        """Test that ParentProfile changes persist to database"""
        parent = ParentFactory(username=_unique_username("persist"))
        profile = ParentProfile.objects.get(user=parent)
        original_telegram = profile.telegram

        profile.telegram = "@new_telegram_handle"
        profile.save()

        refreshed = ParentProfile.objects.get(user=parent)
        assert refreshed.telegram == "@new_telegram_handle"
        assert refreshed.telegram != original_telegram

    def test_parent_user_activation_status(self):
        """Test that created PARENT is active by default"""
        parent = ParentFactory(username=_unique_username("active"))

        assert parent.is_active is True

    def test_parent_user_verification_status(self):
        """Test that created PARENT is not verified by default"""
        parent = ParentFactory(username=_unique_username("verified"))

        assert parent.is_verified is False

    def test_parent_profile_one_to_one_relationship(self):
        """Test that ParentProfile has OneToOne relationship with User"""
        user = ParentFactory(username=_unique_username("onetoone"))
        profile = ParentProfile.objects.get(user=user)

        assert profile.user == user
        assert profile.user_id == user.id

    def test_multiple_parents_have_separate_profiles(self):
        """Test that multiple PARENT users have separate profiles"""
        parent1 = ParentFactory(
            email="parent1@test.com", username=_unique_username("parent1_sep")
        )
        parent2 = ParentFactory(
            email="parent2@test.com", username=_unique_username("parent2_sep")
        )

        profile1 = ParentProfile.objects.get(user=parent1)
        profile2 = ParentProfile.objects.get(user=parent2)

        assert profile1.id != profile2.id
        assert profile1.user_id == parent1.id
        assert profile2.user_id == parent2.id

    def test_parent_profile_queryset_select_related(self):
        """Test that ParentProfile querysets can use select_related"""
        parent = ParentFactory(username=_unique_username("selectrel"))

        queryset = ParentProfile.objects.select_related("user").filter(user_id=parent.id)
        profile = queryset.first()

        assert profile is not None
        assert profile.user_id == parent.id
