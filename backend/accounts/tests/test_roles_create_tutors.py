import uuid
import pytest
from django.db import IntegrityError
from rest_framework.test import APIClient

from accounts.models import User, TutorProfile
from accounts.factories import TutorFactory, UserFactory, StudentFactory


def _unique_username(prefix="tutor"):
    """Generate unique username using UUID"""
    return f"{prefix}_{uuid.uuid4().hex[:8]}"


@pytest.mark.django_db
class TestTutorCreationBasic:
    """Test basic TUTOR creation through factory and direct DB operations"""

    def test_create_tutor_basic(self):
        """Test creating TUTOR with basic fields"""
        user = TutorFactory(
            email="tutor_basic@test.com",
            first_name="Ivan",
            last_name="Ivanov",
            phone="+79991234567",
            username=_unique_username("tutor_basic"),
        )

        assert user.role == User.Role.TUTOR
        assert user.email == "tutor_basic@test.com"
        assert user.first_name == "Ivan"
        assert user.last_name == "Ivanov"
        assert user.phone == "+79991234567"
        assert TutorProfile.objects.filter(user=user).exists()

    def test_create_tutor_with_full_data(self):
        """Test creating TUTOR with all available fields"""
        user = TutorFactory(
            email="tutor_full@test.com",
            first_name="Petr",
            last_name="Petrov",
            phone="+79991234568",
            username="petr_petrov",
        )

        assert user.role == User.Role.TUTOR
        assert user.email == "tutor_full@test.com"
        assert user.first_name == "Petr"
        assert user.last_name == "Petrov"
        assert user.phone == "+79991234568"
        assert user.username == "petr_petrov"
        assert TutorProfile.objects.filter(user=user).exists()

    def test_create_tutor_with_minimal_fields(self):
        """Test creating TUTOR with only required fields"""
        user = TutorFactory(
            email="tutor_minimal@test.com",
            first_name="John",
            last_name="Doe",
            username=_unique_username("tutor_minimal"),
        )

        assert user.role == User.Role.TUTOR
        assert user.first_name == "John"
        assert user.last_name == "Doe"

    def test_create_tutor_preserves_is_staff_sync(self):
        """Test that is_staff is NOT set for TUTOR role (only for ADMIN)"""
        user = TutorFactory(
            email="tutor_staff@test.com",
            first_name="Mark",
            last_name="Smith",
            username=_unique_username("tutor_staff"),
        )

        assert user.role == User.Role.TUTOR
        assert not user.is_staff
        assert not user.is_superuser

    def test_tutor_is_active_by_default(self):
        """Test that created TUTOR is active by default"""
        user = TutorFactory(
            email="tutor_active@test.com", username=_unique_username("tutor_active")
        )

        assert user.is_active is True

    def test_tutor_is_not_verified_by_default(self):
        """Test that created TUTOR is not verified by default"""
        user = TutorFactory(
            email="tutor_verified@test.com",
            username=_unique_username("tutor_verified"),
        )

        assert user.is_verified is False


@pytest.mark.django_db
class TestTutorCreationValidation:
    """Test validation of TUTOR user fields during creation"""

    def test_validate_email_uniqueness(self):
        """Test that duplicate emails are rejected"""
        from accounts.serializers import UserCreateSerializer

        email = "unique_check@test.com"
        user1 = TutorFactory(email=email, username=_unique_username())

        serializer = UserCreateSerializer(
            data={
                "email": email,
                "first_name": "John",
                "last_name": "Doe",
                "role": "tutor",
                "specialization": "Mathematics",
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
            user = TutorFactory(
                email=f"tutor_phone_{idx}@test.com",
                phone=phone,
                username=_unique_username(f"tutor_phone_{idx}"),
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
                role=User.Role.TUTOR,
                phone="invalid_phone",
                username=_unique_username("invalid"),
            )
            user.full_clean()

    def test_validate_required_fields_at_serializer_level(self):
        """Test that serializer enforces required fields"""
        from accounts.serializers import UserCreateSerializer

        serializer = UserCreateSerializer(
            data={"first_name": "John", "last_name": "Doe", "role": "tutor"}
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
                "specialization": "Math",
            }
        )

        assert not serializer.is_valid()
        assert "role" in serializer.errors

    def test_validate_specialization_required_for_tutor(self):
        """Test that specialization is required for TUTOR role"""
        from accounts.serializers import UserCreateSerializer

        serializer = UserCreateSerializer(
            data={
                "email": "test@test.com",
                "first_name": "John",
                "last_name": "Doe",
                "role": "tutor",
            }
        )

        assert not serializer.is_valid()
        assert "specialization" in serializer.errors


@pytest.mark.django_db
class TestTutorCreationProfile:
    """Test TutorProfile auto-creation and initialization"""

    def test_tutor_profile_auto_created(self):
        """Test that TutorProfile is automatically created when TUTOR is created"""
        user = TutorFactory(username=_unique_username())

        assert user.role == User.Role.TUTOR
        tutor_profile = TutorProfile.objects.filter(user=user).first()
        assert tutor_profile is not None
        assert tutor_profile.user_id == user.id

    def test_tutor_profile_default_values(self):
        """Test that TutorProfile is initialized with correct default values"""
        user = TutorFactory(username=_unique_username())
        profile = TutorProfile.objects.get(user=user)

        assert profile.experience_years == 0
        assert profile.bio == ""
        assert profile.specialization == ""
        assert profile.telegram == ""
        assert profile.telegram_id == ""

    def test_tutor_profile_specialization_field(self):
        """Test that specialization field can be set on TutorProfile"""
        user = TutorFactory(username=_unique_username())
        profile = TutorProfile.objects.get(user=user)

        profile.specialization = "Mathematics and Physics"
        profile.save()
        profile.refresh_from_db()

        assert profile.specialization == "Mathematics and Physics"

    def test_tutor_profile_experience_years_field(self):
        """Test that experience_years field can be set on TutorProfile"""
        user = TutorFactory(username=_unique_username())
        profile = TutorProfile.objects.get(user=user)

        profile.experience_years = 7
        profile.save()
        profile.refresh_from_db()

        assert profile.experience_years == 7

    def test_tutor_profile_bio_field(self):
        """Test that bio field can be set on TutorProfile"""
        user = TutorFactory(username=_unique_username())
        profile = TutorProfile.objects.get(user=user)

        bio_text = "I am an experienced tutor specializing in STEM subjects with 10 years of experience."
        profile.bio = bio_text
        profile.save()
        profile.refresh_from_db()

        assert profile.bio == bio_text

    def test_tutor_profile_telegram_field(self):
        """Test that telegram field can be set on TutorProfile"""
        user = TutorFactory(username=_unique_username())
        profile = TutorProfile.objects.get(user=user)

        profile.telegram = "@tutor_username"
        profile.save()
        profile.refresh_from_db()

        assert profile.telegram == "@tutor_username"

    def test_tutor_profile_telegram_id_field(self):
        """Test that telegram_id field can be set on TutorProfile"""
        user = TutorFactory(username=_unique_username())
        profile = TutorProfile.objects.get(user=user)

        profile.telegram_id = "123456789"
        profile.save()
        profile.refresh_from_db()

        assert profile.telegram_id == "123456789"

    def test_tutor_profile_created_via_factory(self):
        """Test that TutorProfile is created when using TutorFactory"""
        user = TutorFactory(
            email="tutor_factory@test.com",
            first_name="Alice",
            last_name="Brown",
            username=_unique_username("tutor_factory"),
        )

        assert TutorProfile.objects.filter(user=user).exists()
        profile = TutorProfile.objects.get(user=user)
        assert profile.user == user

    def test_tutor_profile_full_data(self):
        """Test TutorProfile with complete data"""
        user = TutorFactory(
            email="complete_tutor@test.com", username=_unique_username("complete")
        )
        profile = TutorProfile.objects.get(user=user)

        profile.specialization = "English and Literature"
        profile.experience_years = 12
        profile.bio = "Certified English tutor with 12 years of experience"
        profile.telegram = "@english_tutor"
        profile.telegram_id = "987654321"
        profile.save()

        profile.refresh_from_db()

        assert profile.specialization == "English and Literature"
        assert profile.experience_years == 12
        assert profile.bio == "Certified English tutor with 12 years of experience"
        assert profile.telegram == "@english_tutor"
        assert profile.telegram_id == "987654321"


@pytest.mark.django_db
class TestTutorCreationStudentRelation:
    """Test TUTOR ability to create students (created_by_tutor relation)"""

    def test_tutor_can_create_student_by_relation(self):
        """Test that TUTOR user can be set as created_by_tutor for STUDENT"""
        tutor = TutorFactory(username=_unique_username("tutor"))
        student = StudentFactory(
            created_by_tutor=tutor, username=_unique_username("student")
        )

        assert student.created_by_tutor == tutor
        assert student.created_by_tutor.role == User.Role.TUTOR

    def test_student_created_by_tutor_relation_persists(self):
        """Test that created_by_tutor relation persists in DB"""
        tutor = TutorFactory(
            email="tutor_creator@test.com", username=_unique_username("tutor_creator")
        )
        student = StudentFactory(
            email="student_created@test.com",
            created_by_tutor=tutor,
            username=_unique_username("student_created"),
        )

        retrieved_student = User.objects.get(id=student.id)
        assert retrieved_student.created_by_tutor_id == tutor.id

    def test_tutor_has_created_users_relation(self):
        """Test that TUTOR has reverse relation to created students"""
        tutor = TutorFactory(username=_unique_username("tutor"))
        student1 = StudentFactory(
            created_by_tutor=tutor, username=_unique_username("student1")
        )
        student2 = StudentFactory(
            created_by_tutor=tutor, username=_unique_username("student2")
        )

        created_users = tutor.created_users.all()
        assert created_users.count() == 2
        assert student1 in created_users
        assert student2 in created_users

    def test_created_by_tutor_must_be_tutor_role(self):
        """Test that created_by_tutor must be a TUTOR, not other role"""
        from django.core.exceptions import ValidationError

        non_tutor = StudentFactory(username=_unique_username("non_tutor"))
        student = StudentFactory(username=_unique_username("student"))

        student.created_by_tutor = non_tutor
        with pytest.raises(ValidationError):
            student.full_clean()

    def test_created_by_tutor_must_be_active(self):
        """Test that created_by_tutor must be active"""
        from django.core.exceptions import ValidationError

        inactive_tutor = TutorFactory(
            is_active=False, username=_unique_username("inactive_tutor")
        )
        student = StudentFactory(username=_unique_username("student"))

        student.created_by_tutor = inactive_tutor
        with pytest.raises(ValidationError):
            student.full_clean()

    def test_tutor_cannot_set_created_by_tutor_to_self(self):
        """Test that TUTOR cannot set created_by_tutor to itself"""
        from django.core.exceptions import ValidationError

        tutor = TutorFactory(username=_unique_username("tutor"))
        with pytest.raises(ValidationError):
            tutor.created_by_tutor = tutor
            tutor.full_clean()

    def test_multiple_tutors_can_create_students(self):
        """Test that multiple different TUTORs can create students"""
        tutor1 = TutorFactory(
            email="tutor1@test.com", username=_unique_username("tutor1")
        )
        tutor2 = TutorFactory(
            email="tutor2@test.com", username=_unique_username("tutor2")
        )

        student1 = StudentFactory(
            created_by_tutor=tutor1, username=_unique_username("student1")
        )
        student2 = StudentFactory(
            created_by_tutor=tutor2, username=_unique_username("student2")
        )

        assert student1.created_by_tutor == tutor1
        assert student2.created_by_tutor == tutor2
        assert tutor1.created_users.count() == 1
        assert tutor2.created_users.count() == 1


@pytest.mark.django_db
class TestTutorCreationTelegramId:
    """Test Telegram ID handling for TUTOR creation"""

    def test_tutor_telegram_id_saved(self):
        """Test that telegram_id is saved if provided"""
        user = TutorFactory(
            telegram_id=123456789, username=_unique_username("tutor_tg1")
        )

        assert user.telegram_id == 123456789

    def test_tutor_telegram_id_unique(self):
        """Test that telegram_id must be unique"""
        telegram_id = 999888777
        user1 = TutorFactory(
            telegram_id=telegram_id, username=_unique_username("tutor_tg1")
        )

        with pytest.raises(IntegrityError):
            TutorFactory(
                telegram_id=telegram_id, username=_unique_username("tutor_tg2")
            )

    def test_tutor_telegram_id_optional(self):
        """Test that telegram_id is optional"""
        user = TutorFactory(telegram_id=None, username=_unique_username("tutor_notg"))

        assert user.telegram_id is None

    def test_tutor_telegram_id_in_profile(self):
        """Test that telegram_id can also be set in TutorProfile"""
        user = TutorFactory(username=_unique_username("tutor_tg_profile"))
        profile = TutorProfile.objects.get(user=user)

        profile.telegram_id = "555666777"
        profile.save()
        profile.refresh_from_db()

        assert profile.telegram_id == "555666777"


@pytest.mark.django_db
class TestTutorCreationErrors:
    """Test error cases during TUTOR creation"""

    def test_error_duplicate_email_serializer_validation(self):
        """Test that serializer validates duplicate emails"""
        from accounts.serializers import UserCreateSerializer

        UserFactory(email="shared@test.com", role=User.Role.STUDENT)

        serializer = UserCreateSerializer(
            data={
                "email": "shared@test.com",
                "first_name": "John",
                "last_name": "Doe",
                "role": "tutor",
                "specialization": "Math",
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
                "role": "tutor",
                "specialization": "Math",
            }
        )

        assert not serializer.is_valid()
        assert "email" in serializer.errors

    def test_error_missing_specialization_validation(self):
        """Test that specialization is required for TUTOR"""
        from accounts.serializers import UserCreateSerializer

        unique_email = f"tutor_{uuid.uuid4().hex[:8]}@test.com"
        serializer = UserCreateSerializer(
            data={
                "email": unique_email,
                "first_name": "John",
                "last_name": "Doe",
                "role": "tutor",
            }
        )

        assert not serializer.is_valid()
        assert "specialization" in serializer.errors

    def test_error_tutor_role_supported(self):
        """Test that User model supports TUTOR role"""
        user = User(
            email="tutor@test.com",
            first_name="John",
            last_name="Doe",
            role=User.Role.TUTOR,
        )
        assert user.role == User.Role.TUTOR

    def test_error_invalid_phone_format_validation(self):
        """Test that invalid phone format is caught by validation"""
        from django.core.exceptions import ValidationError

        user = User(
            email="test@test.com",
            first_name="John",
            last_name="Doe",
            role=User.Role.TUTOR,
            phone="invalid",
        )

        with pytest.raises(ValidationError):
            user.full_clean()

    def test_error_duplicate_username_raises_integrity_error(self):
        """Test that duplicate usernames raise IntegrityError"""
        TutorFactory(username="unique_tutor")

        with pytest.raises(IntegrityError):
            TutorFactory(username="unique_tutor")


@pytest.mark.django_db
class TestTutorCreationCascadeDelete:
    """Test CASCADE delete behavior when TUTOR is deleted"""

    def test_tutor_profile_deleted_with_user(self):
        """Test that TutorProfile is deleted when User is deleted (CASCADE)"""
        user = TutorFactory(
            email="tutor_delete@test.com", username=_unique_username("tutor_del")
        )
        profile = TutorProfile.objects.get(user=user)
        profile_id = profile.id

        user.delete()

        assert not TutorProfile.objects.filter(id=profile_id).exists()

    def test_tutor_profile_cascade_preserves_other_profiles(self):
        """Test that deleting TUTOR doesn't affect other profiles"""
        tutor = TutorFactory(
            email="tutor_delete@test.com",
            username=_unique_username("tutor_del1"),
        )
        other_tutor = TutorFactory(
            email="other_tutor@test.com",
            username=_unique_username("other_tutor"),
        )

        tutor.delete()

        assert TutorProfile.objects.filter(user=other_tutor).exists()

    def test_tutor_user_email_released_after_deletion(self):
        """Test that email is released after user deletion"""
        email = "tutor_recreate@test.com"
        user1 = TutorFactory(email=email, username=_unique_username("tutor_rec1"))
        user1_id = user1.id

        user1.delete()

        assert not User.objects.filter(id=user1_id).exists()

        user2 = TutorFactory(email=email, username=_unique_username("tutor_rec2"))
        assert user2.id != user1_id
        assert user2.email == email

    def test_tutor_profile_string_representation(self):
        """Test TutorProfile __str__ method"""
        user = TutorFactory(
            first_name="John", last_name="Doe", username=_unique_username("tutor_str")
        )
        profile = TutorProfile.objects.get(user=user)

        str_repr = str(profile)
        assert "John Doe" in str_repr
        assert "тьютора" in str_repr or "Профиль" in str_repr

    def test_delete_tutor_with_created_students(self):
        """Test that deleting TUTOR doesn't cascade delete created students"""
        tutor = TutorFactory(username=_unique_username("tutor_creator"))
        student = StudentFactory(
            created_by_tutor=tutor, username=_unique_username("student")
        )
        student_id = student.id

        tutor.delete()

        retrieved_student = User.objects.get(id=student_id)
        assert retrieved_student.created_by_tutor is None

    def test_delete_tutor_sets_created_by_tutor_to_null(self):
        """Test that deleting TUTOR sets created_by_tutor to NULL for students"""
        tutor = TutorFactory(username=_unique_username("tutor"))
        student1 = StudentFactory(
            created_by_tutor=tutor, username=_unique_username("student1")
        )
        student2 = StudentFactory(
            created_by_tutor=tutor, username=_unique_username("student2")
        )

        tutor.delete()

        student1.refresh_from_db()
        student2.refresh_from_db()

        assert student1.created_by_tutor is None
        assert student2.created_by_tutor is None


@pytest.mark.django_db
class TestTutorCreationDatabasePersistence:
    """Test database consistency for TUTOR creation"""

    def test_tutor_data_persisted_in_db(self):
        """Verify all TUTOR fields saved correctly with refresh_from_db()"""
        user = TutorFactory(
            email="db_test@test.com",
            first_name="Bob",
            last_name="Builder",
            phone="+79991234568",
            username=_unique_username("db_test"),
        )

        retrieved_user = User.objects.get(email="db_test@test.com")
        assert retrieved_user.id == user.id
        assert retrieved_user.role == User.Role.TUTOR
        assert retrieved_user.first_name == "Bob"
        assert retrieved_user.last_name == "Builder"
        assert retrieved_user.phone == "+79991234568"

        retrieved_profile = TutorProfile.objects.get(user_id=user.id)
        assert retrieved_profile.user_id == user.id

    def test_multiple_tutors_creation(self):
        """Create multiple TUTORs, all unique"""
        tutors = [
            TutorFactory(
                email=f"tutor{i}@test.com",
                first_name=f"Tutor{i}",
                username=_unique_username(f"tutor{i}"),
            )
            for i in range(5)
        ]

        assert len(tutors) == 5
        for idx, tutor in enumerate(tutors):
            assert tutor.role == User.Role.TUTOR
            assert tutor.email == f"tutor{idx}@test.com"
            assert TutorProfile.objects.filter(user=tutor).exists()

    def test_tutor_queryset_filtering(self):
        """Test filtering TUTORs from queryset"""
        tutor1 = TutorFactory(
            email="tutor1@test.com", username=_unique_username("tutor1")
        )
        tutor2 = TutorFactory(
            email="tutor2@test.com", username=_unique_username("tutor2")
        )
        student = StudentFactory(
            email="student@test.com", username=_unique_username("student")
        )

        tutors = User.objects.filter(role=User.Role.TUTOR)
        assert tutor1 in tutors
        assert tutor2 in tutors
        assert student not in tutors

    def test_tutor_factory_creates_valid_user(self):
        """Test that TutorFactory creates a valid user object"""
        tutor = TutorFactory(username=_unique_username("valid"))

        assert tutor.id is not None
        assert tutor.username is not None
        assert tutor.email is not None
        assert tutor.first_name is not None
        assert tutor.last_name is not None
        assert tutor.role == User.Role.TUTOR
        assert tutor.is_active is True
        assert tutor.password is not None

    def test_tutor_profile_persistence(self):
        """Test that TutorProfile changes persist to database"""
        tutor = TutorFactory(username=_unique_username("persist"))
        profile = TutorProfile.objects.get(user=tutor)
        original_specialization = profile.specialization

        profile.specialization = "New Specialization"
        profile.save()

        refreshed = TutorProfile.objects.get(user=tutor)
        assert refreshed.specialization == "New Specialization"
        assert refreshed.specialization != original_specialization

    def test_tutor_user_activation_status(self):
        """Test that created TUTOR is active by default"""
        tutor = TutorFactory(username=_unique_username("active"))

        assert tutor.is_active is True

    def test_tutor_user_verification_status(self):
        """Test that created TUTOR is not verified by default"""
        tutor = TutorFactory(username=_unique_username("verified"))

        assert tutor.is_verified is False

    def test_tutor_profile_one_to_one_relationship(self):
        """Test that TutorProfile has OneToOne relationship with User"""
        user = TutorFactory(username=_unique_username("onetoone"))
        profile = TutorProfile.objects.get(user=user)

        assert profile.user == user
        assert profile.user_id == user.id

    def test_multiple_tutors_have_separate_profiles(self):
        """Test that multiple TUTOR users have separate profiles"""
        tutor1 = TutorFactory(
            email="tutor1@test.com", username=_unique_username("tutor1_sep")
        )
        tutor2 = TutorFactory(
            email="tutor2@test.com", username=_unique_username("tutor2_sep")
        )

        profile1 = TutorProfile.objects.get(user=tutor1)
        profile2 = TutorProfile.objects.get(user=tutor2)

        assert profile1.id != profile2.id
        assert profile1.user_id == tutor1.id
        assert profile2.user_id == tutor2.id

    def test_tutor_profile_queryset_select_related(self):
        """Test that TutorProfile querysets can use select_related"""
        tutor = TutorFactory(username=_unique_username("selectrel"))

        queryset = TutorProfile.objects.select_related("user").filter(user_id=tutor.id)
        profile = queryset.first()

        assert profile is not None
        assert profile.user_id == tutor.id
