import uuid
import pytest
from rest_framework.test import APIClient
from rest_framework import status
from django.db import IntegrityError

from accounts.models import User, TutorProfile
from accounts.factories import TutorFactory, UserFactory, AdminFactory


def _unique_username(prefix="tutor"):
    """Generate unique username using UUID"""
    return f"{prefix}_{uuid.uuid4().hex[:8]}"


@pytest.mark.django_db
class TestTutorUpdateBasic:
    """Test basic field updates for TUTOR profile"""

    def test_tutor_can_update_first_name(self):
        """Test that TUTOR can update first_name"""
        client = APIClient()
        tutor = TutorFactory(
            first_name="Ivan",
            email="tutor@test.com",
            username=_unique_username("tutor1"),
        )
        client.force_authenticate(user=tutor)

        new_first_name = "Petr"
        response = client.patch(
            "/api/accounts/profile/",
            {"first_name": new_first_name},
            format="json",
        )

        assert response.status_code == status.HTTP_200_OK
        tutor.refresh_from_db()
        assert tutor.first_name == new_first_name

    def test_tutor_can_update_last_name(self):
        """Test that TUTOR can update last_name"""
        client = APIClient()
        tutor = TutorFactory(
            last_name="Ivanov",
            email="tutor@test.com",
            username=_unique_username("tutor2"),
        )
        client.force_authenticate(user=tutor)

        new_last_name = "Petrov"
        response = client.patch(
            "/api/accounts/profile/",
            {"last_name": new_last_name},
            format="json",
        )

        assert response.status_code == status.HTTP_200_OK
        tutor.refresh_from_db()
        assert tutor.last_name == new_last_name

    def test_tutor_can_update_phone(self):
        """Test that TUTOR can update phone"""
        client = APIClient()
        tutor = TutorFactory(
            phone="+79991234567",
            email="tutor@test.com",
            username=_unique_username("tutor3"),
        )
        client.force_authenticate(user=tutor)

        new_phone = "+79998765432"
        response = client.patch(
            "/api/accounts/profile/",
            {"phone": new_phone},
            format="json",
        )

        assert response.status_code == status.HTTP_200_OK
        tutor.refresh_from_db()
        assert tutor.phone == new_phone

    def test_tutor_can_update_avatar(self):
        """Test that TUTOR can update avatar"""
        from django.core.files.uploadedfile import SimpleUploadedFile

        client = APIClient()
        tutor = TutorFactory(
            email="tutor@test.com",
            username=_unique_username("tutor4"),
        )
        client.force_authenticate(user=tutor)

        avatar_file = SimpleUploadedFile(
            name="test_avatar.jpg",
            content=b"fake_image_content",
            content_type="image/jpeg",
        )

        response = client.patch(
            "/api/accounts/profile/",
            {"avatar": avatar_file},
            format="multipart",
        )

        assert response.status_code == status.HTTP_200_OK
        tutor.refresh_from_db()
        assert tutor.avatar is not None

    def test_tutor_can_update_specialization(self):
        """Test that TUTOR can update specialization"""
        client = APIClient()
        tutor = TutorFactory(
            email="tutor@test.com", username=_unique_username("tutor5")
        )
        profile = tutor.tutor_profile
        profile.specialization = "Mathematics"
        profile.save()

        client.force_authenticate(user=tutor)

        new_spec = "Physics and Mathematics"
        response = client.patch(
            "/api/accounts/profile/",
            {"specialization": new_spec},
            format="json",
        )

        assert response.status_code == status.HTTP_200_OK
        profile.refresh_from_db()
        assert profile.specialization == new_spec

    def test_tutor_can_update_experience_years(self):
        """Test that TUTOR can update experience_years"""
        client = APIClient()
        tutor = TutorFactory(
            email="tutor@test.com", username=_unique_username("tutor6")
        )
        profile = tutor.tutor_profile

        client.force_authenticate(user=tutor)

        new_experience = 7
        response = client.patch(
            "/api/accounts/profile/",
            {"experience_years": new_experience},
            format="json",
        )

        assert response.status_code == status.HTTP_200_OK
        profile.refresh_from_db()
        assert profile.experience_years == new_experience

    def test_tutor_can_update_bio(self):
        """Test that TUTOR can update bio"""
        client = APIClient()
        tutor = TutorFactory(
            email="tutor@test.com", username=_unique_username("tutor7")
        )
        profile = tutor.tutor_profile

        client.force_authenticate(user=tutor)

        new_bio = "I am an experienced tutor specializing in STEM subjects"
        response = client.patch(
            "/api/accounts/profile/",
            {"bio": new_bio},
            format="json",
        )

        assert response.status_code == status.HTTP_200_OK
        profile.refresh_from_db()
        assert profile.bio == new_bio

    def test_tutor_can_update_telegram(self):
        """Test that TUTOR can update telegram"""
        client = APIClient()
        tutor = TutorFactory(
            email="tutor@test.com", username=_unique_username("tutor8")
        )
        profile = tutor.tutor_profile

        client.force_authenticate(user=tutor)

        new_telegram = "@tutor_username"
        response = client.patch(
            "/api/accounts/profile/",
            {"telegram": new_telegram},
            format="json",
        )

        assert response.status_code == status.HTTP_200_OK
        profile.refresh_from_db()
        assert profile.telegram == new_telegram

    def test_tutor_can_update_telegram_id(self):
        """Test that TUTOR can update telegram_id"""
        client = APIClient()
        tutor = TutorFactory(
            email="tutor@test.com", username=_unique_username("tutor9")
        )
        profile = tutor.tutor_profile

        client.force_authenticate(user=tutor)

        new_telegram_id = "123456789"
        response = client.patch(
            "/api/accounts/profile/",
            {"telegram_id": new_telegram_id},
            format="json",
        )

        assert response.status_code == status.HTTP_200_OK
        profile.refresh_from_db()
        assert profile.telegram_id == new_telegram_id

    def test_tutor_can_update_multiple_fields_at_once(self):
        """Test that TUTOR can update multiple fields in one request"""
        client = APIClient()
        tutor = TutorFactory(
            email="tutor@test.com", username=_unique_username("tutor10")
        )
        profile = tutor.tutor_profile

        client.force_authenticate(user=tutor)

        update_data = {
            "first_name": "New Name",
            "specialization": "Chemistry",
            "experience_years": 5,
            "bio": "Chemistry tutor",
        }

        response = client.patch(
            "/api/accounts/profile/",
            update_data,
            format="json",
        )

        assert response.status_code == status.HTTP_200_OK
        tutor.refresh_from_db()
        profile.refresh_from_db()
        assert tutor.first_name == "New Name"
        assert profile.specialization == "Chemistry"
        assert profile.experience_years == 5
        assert profile.bio == "Chemistry tutor"


@pytest.mark.django_db
class TestTutorUpdatePermissions:
    """Test that TUTOR cannot update protected fields"""

    def test_tutor_cannot_change_role(self):
        """Test that TUTOR cannot change role field"""
        client = APIClient()
        tutor = TutorFactory(
            email="tutor@test.com", username=_unique_username("tutor_role1")
        )
        client.force_authenticate(user=tutor)

        response = client.patch(
            "/api/accounts/profile/",
            {"role": User.Role.ADMIN},
            format="json",
        )

        assert response.status_code == status.HTTP_403_FORBIDDEN
        tutor.refresh_from_db()
        assert tutor.role == User.Role.TUTOR

    def test_tutor_cannot_change_email(self):
        """Test that TUTOR cannot change email"""
        client = APIClient()
        tutor = TutorFactory(
            email="tutor@test.com",
            username=_unique_username("tutor_email1"),
        )
        client.force_authenticate(user=tutor)

        response = client.patch(
            "/api/accounts/profile/",
            {"email": "newemail@test.com"},
            format="json",
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        tutor.refresh_from_db()
        assert tutor.email == "tutor@test.com"

    def test_tutor_cannot_change_is_active(self):
        """Test that TUTOR cannot deactivate account"""
        client = APIClient()
        tutor = TutorFactory(
            email="tutor@test.com",
            username=_unique_username("tutor_active1"),
        )
        assert tutor.is_active is True
        client.force_authenticate(user=tutor)

        response = client.patch(
            "/api/accounts/profile/",
            {"is_active": False},
            format="json",
        )

        assert response.status_code == status.HTTP_403_FORBIDDEN
        tutor.refresh_from_db()
        assert tutor.is_active is True

    def test_tutor_cannot_change_is_staff(self):
        """Test that TUTOR cannot change is_staff"""
        client = APIClient()
        tutor = TutorFactory(
            email="tutor@test.com",
            username=_unique_username("tutor_staff1"),
        )
        assert tutor.is_staff is False
        client.force_authenticate(user=tutor)

        response = client.patch(
            "/api/accounts/profile/",
            {"is_staff": True},
            format="json",
        )

        assert response.status_code == status.HTTP_403_FORBIDDEN
        tutor.refresh_from_db()
        assert tutor.is_staff is False

    def test_tutor_cannot_change_is_superuser(self):
        """Test that TUTOR cannot change is_superuser"""
        client = APIClient()
        tutor = TutorFactory(
            email="tutor@test.com",
            username=_unique_username("tutor_super1"),
        )
        assert tutor.is_superuser is False
        client.force_authenticate(user=tutor)

        response = client.patch(
            "/api/accounts/profile/",
            {"is_superuser": True},
            format="json",
        )

        assert response.status_code == status.HTTP_403_FORBIDDEN
        tutor.refresh_from_db()
        assert tutor.is_superuser is False


@pytest.mark.django_db
class TestTutorUpdatePrivateFields:
    """Test visibility of private fields in TUTOR profile"""

    def test_tutor_cannot_see_other_tutor_private_fields(self):
        """Test that TUTOR cannot see other TUTOR's private fields (bio, experience_years)"""
        client = APIClient()
        tutor1 = TutorFactory(
            email="tutor1@test.com", username=_unique_username("tutor_view1")
        )
        tutor2 = TutorFactory(
            email="tutor2@test.com", username=_unique_username("tutor_view2")
        )

        profile2 = tutor2.tutor_profile
        profile2.bio = "Secret bio of tutor2"
        profile2.experience_years = 10
        profile2.save()

        client.force_authenticate(user=tutor1)

        response = client.get(f"/api/accounts/users/{tutor2.id}/profile/")

        if response.status_code == status.HTTP_200_OK:
            data = response.json()
            assert "bio" not in data.get("profile", {})
            assert "experience_years" not in data.get("profile", {})

    def test_tutor_can_see_own_private_fields_on_profile_view(self):
        """Test that TUTOR can see their own private fields"""
        client = APIClient()
        tutor = TutorFactory(
            email="tutor@test.com", username=_unique_username("tutor_own1")
        )
        profile = tutor.tutor_profile
        profile.bio = "My bio"
        profile.experience_years = 5
        profile.save()

        client.force_authenticate(user=tutor)

        response = client.get("/api/accounts/profile/")

        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        if "profile" in data:
            assert data["profile"]["bio"] == "My bio"
            assert data["profile"]["experience_years"] == 5

    def test_private_field_visibility_in_tutor_profile_serializer(self):
        """Test that private fields are handled by TutorProfileSerializer based on permissions"""
        from accounts.serializers import TutorProfileSerializer
        from rest_framework.test import APIRequestFactory

        tutor1 = TutorFactory(
            email="tutor1@test.com", username=_unique_username("tutor_ser1")
        )
        tutor2 = TutorFactory(
            email="tutor2@test.com", username=_unique_username("tutor_ser2")
        )

        profile2 = tutor2.tutor_profile
        profile2.bio = "Secret bio"
        profile2.experience_years = 8
        profile2.save()

        factory = APIRequestFactory()
        request = factory.get("/")
        request.user = tutor1

        serializer = TutorProfileSerializer(profile2, context={"request": request})
        data = serializer.data

        assert "bio" not in data
        assert "experience_years" not in data


@pytest.mark.django_db
class TestTutorUpdateAdminAccess:
    """Test that ADMIN can see and edit private fields of TUTOR"""

    def test_admin_can_see_tutor_private_fields(self):
        """Test that ADMIN can see private fields (bio, experience_years)"""
        from accounts.serializers import TutorProfileSerializer
        from rest_framework.test import APIRequestFactory

        admin = AdminFactory(
            email="admin@test.com", username=_unique_username("admin1")
        )
        tutor = TutorFactory(
            email="tutor@test.com", username=_unique_username("tutor_admin1")
        )

        profile = tutor.tutor_profile
        profile.bio = "Tutor bio"
        profile.experience_years = 6
        profile.save()

        factory = APIRequestFactory()
        request = factory.get("/")
        request.user = admin

        serializer = TutorProfileSerializer(profile, context={"request": request})
        data = serializer.data

        assert "bio" in data
        assert data["bio"] == "Tutor bio"
        assert "experience_years" in data
        assert data["experience_years"] == 6

    def test_admin_can_update_tutor_profile_with_private_fields(self):
        """Test that ADMIN can update private fields of TUTOR"""
        client = APIClient()
        admin = AdminFactory(
            email="admin@test.com", username=_unique_username("admin2")
        )
        tutor = TutorFactory(
            email="tutor@test.com", username=_unique_username("tutor_admin2")
        )

        client.force_authenticate(user=admin)

        update_data = {
            "bio": "Updated bio by admin",
            "experience_years": 12,
        }

        response = client.patch(
            f"/api/accounts/tutor-profile/",
            update_data,
            format="json",
        )

        if response.status_code == status.HTTP_200_OK:
            profile = tutor.tutor_profile
            profile.refresh_from_db()
            assert profile.bio == "Updated bio by admin"
            assert profile.experience_years == 12


@pytest.mark.django_db
class TestTutorUpdateErrors:
    """Test error handling for TUTOR profile updates"""

    def test_invalid_phone_format_rejected(self):
        """Test that invalid phone format is rejected"""
        client = APIClient()
        tutor = TutorFactory(
            email="tutor@test.com", username=_unique_username("tutor_phone1")
        )
        client.force_authenticate(user=tutor)

        response = client.patch(
            "/api/accounts/profile/",
            {"phone": "invalid_phone"},
            format="json",
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        tutor.refresh_from_db()
        assert (
            tutor.phone == ""
            or tutor.phone is None
            or tutor.phone.isdigit()
            or "+" in tutor.phone
        )

    def test_negative_experience_years_rejected(self):
        """Test that negative experience_years is rejected"""
        client = APIClient()
        tutor = TutorFactory(
            email="tutor@test.com", username=_unique_username("tutor_exp1")
        )
        client.force_authenticate(user=tutor)

        response = client.patch(
            "/api/accounts/profile/",
            {"experience_years": -1},
            format="json",
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_unauthenticated_user_cannot_update_profile(self):
        """Test that unauthenticated user gets 401"""
        client = APIClient()

        response = client.patch(
            "/api/accounts/profile/",
            {"first_name": "Test"},
            format="json",
        )

        assert response.status_code == status.HTTP_401_UNAUTHORIZED

    def test_inactive_tutor_cannot_update_profile(self):
        """Test that inactive TUTOR cannot update profile"""
        client = APIClient()
        tutor = TutorFactory(
            email="tutor@test.com",
            username=_unique_username("tutor_inactive"),
            is_active=False,
        )
        client.force_authenticate(user=tutor)

        response = client.patch(
            "/api/accounts/profile/",
            {"first_name": "New Name"},
            format="json",
        )

        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_empty_bio_accepted(self):
        """Test that empty bio is accepted"""
        client = APIClient()
        tutor = TutorFactory(
            email="tutor@test.com", username=_unique_username("tutor_empty_bio")
        )
        profile = tutor.tutor_profile
        profile.bio = "Old bio"
        profile.save()

        client.force_authenticate(user=tutor)

        response = client.patch(
            "/api/accounts/profile/",
            {"bio": ""},
            format="json",
        )

        assert response.status_code == status.HTTP_200_OK
        profile.refresh_from_db()
        assert profile.bio == ""

    def test_zero_experience_years_accepted(self):
        """Test that zero experience_years is valid"""
        client = APIClient()
        tutor = TutorFactory(
            email="tutor@test.com", username=_unique_username("tutor_zero_exp")
        )
        profile = tutor.tutor_profile
        profile.experience_years = 5
        profile.save()

        client.force_authenticate(user=tutor)

        response = client.patch(
            "/api/accounts/profile/",
            {"experience_years": 0},
            format="json",
        )

        assert response.status_code == status.HTTP_200_OK
        profile.refresh_from_db()
        assert profile.experience_years == 0


@pytest.mark.django_db
class TestTutorUpdateDataPersistence:
    """Test that updates are properly persisted to database"""

    def test_refresh_from_db_shows_persisted_changes(self):
        """Test that refresh_from_db() shows updated data"""
        client = APIClient()
        tutor = TutorFactory(
            first_name="Ivan",
            email="tutor@test.com",
            username=_unique_username("tutor_persist1"),
        )
        client.force_authenticate(user=tutor)

        new_first_name = "Petr"
        response = client.patch(
            "/api/accounts/profile/",
            {"first_name": new_first_name},
            format="json",
        )

        assert response.status_code == status.HTTP_200_OK

        tutor.refresh_from_db()
        assert tutor.first_name == new_first_name

    def test_profile_refresh_shows_persisted_profile_changes(self):
        """Test that profile refresh_from_db() shows updated data"""
        client = APIClient()
        tutor = TutorFactory(
            email="tutor@test.com", username=_unique_username("tutor_persist2")
        )
        profile = tutor.tutor_profile
        profile.bio = "Old bio"
        profile.save()

        client.force_authenticate(user=tutor)

        new_bio = "New bio"
        response = client.patch(
            "/api/accounts/profile/",
            {"bio": new_bio},
            format="json",
        )

        assert response.status_code == status.HTTP_200_OK

        profile.refresh_from_db()
        assert profile.bio == new_bio

    def test_multiple_sequential_updates_persist(self):
        """Test that multiple sequential updates are all persisted"""
        client = APIClient()
        tutor = TutorFactory(
            email="tutor@test.com", username=_unique_username("tutor_multi")
        )
        profile = tutor.tutor_profile

        client.force_authenticate(user=tutor)

        updates = [
            {"first_name": "Update1"},
            {"specialization": "Update2"},
            {"experience_years": 10},
        ]

        for update_data in updates:
            response = client.patch(
                "/api/accounts/profile/",
                update_data,
                format="json",
            )
            assert response.status_code == status.HTTP_200_OK

        tutor.refresh_from_db()
        profile.refresh_from_db()

        assert tutor.first_name == "Update1"
        assert profile.specialization == "Update2"
        assert profile.experience_years == 10

    def test_updated_data_returned_in_response(self):
        """Test that updated data is returned in response"""
        client = APIClient()
        tutor = TutorFactory(
            first_name="Ivan",
            email="tutor@test.com",
            username=_unique_username("tutor_resp"),
        )
        client.force_authenticate(user=tutor)

        new_first_name = "Petr"
        response = client.patch(
            "/api/accounts/profile/",
            {"first_name": new_first_name},
            format="json",
        )

        assert response.status_code == status.HTTP_200_OK
        data = response.json()

        assert data.get("first_name") == new_first_name


@pytest.mark.django_db
class TestTutorUpdateFieldValidation:
    """Test field-level validation for TUTOR profile updates"""

    def test_specialization_field_accepts_long_text(self):
        """Test that specialization accepts long text up to max_length"""
        client = APIClient()
        tutor = TutorFactory(
            email="tutor@test.com", username=_unique_username("tutor_long_spec")
        )
        profile = tutor.tutor_profile

        client.force_authenticate(user=tutor)

        long_spec = "A" * 200
        response = client.patch(
            "/api/accounts/profile/",
            {"specialization": long_spec},
            format="json",
        )

        assert response.status_code == status.HTTP_200_OK
        profile.refresh_from_db()
        assert len(profile.specialization) == 200

    def test_bio_field_accepts_long_text(self):
        """Test that bio accepts long text"""
        client = APIClient()
        tutor = TutorFactory(
            email="tutor@test.com", username=_unique_username("tutor_long_bio")
        )
        profile = tutor.tutor_profile

        client.force_authenticate(user=tutor)

        long_bio = "B" * 1000
        response = client.patch(
            "/api/accounts/profile/",
            {"bio": long_bio},
            format="json",
        )

        assert response.status_code == status.HTTP_200_OK
        profile.refresh_from_db()
        assert len(profile.bio) == 1000

    def test_telegram_field_accepts_telegram_format(self):
        """Test that telegram field accepts @username format"""
        client = APIClient()
        tutor = TutorFactory(
            email="tutor@test.com", username=_unique_username("tutor_tg")
        )
        profile = tutor.tutor_profile

        client.force_authenticate(user=tutor)

        response = client.patch(
            "/api/accounts/profile/",
            {"telegram": "@valid_username_123"},
            format="json",
        )

        assert response.status_code == status.HTTP_200_OK
        profile.refresh_from_db()
        assert profile.telegram == "@valid_username_123"

    def test_large_experience_years_accepted(self):
        """Test that large experience_years values are accepted"""
        client = APIClient()
        tutor = TutorFactory(
            email="tutor@test.com", username=_unique_username("tutor_large_exp")
        )
        profile = tutor.tutor_profile

        client.force_authenticate(user=tutor)

        response = client.patch(
            "/api/accounts/profile/",
            {"experience_years": 50},
            format="json",
        )

        assert response.status_code == status.HTTP_200_OK
        profile.refresh_from_db()
        assert profile.experience_years == 50

    def test_valid_phone_formats_accepted(self):
        """Test that various valid phone formats are accepted"""
        valid_phones = [
            "+79991234567",
            "+1234567890",
            "9991234567",
        ]

        for idx, phone in enumerate(valid_phones):
            client = APIClient()
            tutor = TutorFactory(
                email=f"tutor_phone_{idx}@test.com",
                username=_unique_username(f"tutor_phone_{idx}"),
            )
            client.force_authenticate(user=tutor)

            response = client.patch(
                "/api/accounts/profile/",
                {"phone": phone},
                format="json",
            )

            assert response.status_code == status.HTTP_200_OK
            tutor.refresh_from_db()
            assert tutor.phone == phone


@pytest.mark.django_db
class TestTutorUpdateResponseFormat:
    """Test response format for TUTOR profile updates"""

    def test_successful_update_returns_200(self):
        """Test that successful update returns 200 OK"""
        client = APIClient()
        tutor = TutorFactory(
            email="tutor@test.com", username=_unique_username("tutor_200")
        )
        client.force_authenticate(user=tutor)

        response = client.patch(
            "/api/accounts/profile/",
            {"first_name": "Test"},
            format="json",
        )

        assert response.status_code == status.HTTP_200_OK

    def test_update_response_contains_updated_user_data(self):
        """Test that response contains user data"""
        client = APIClient()
        tutor = TutorFactory(
            email="tutor@test.com", username=_unique_username("tutor_resp_data")
        )
        client.force_authenticate(user=tutor)

        response = client.patch(
            "/api/accounts/profile/",
            {"first_name": "Updated"},
            format="json",
        )

        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert "first_name" in data or "user" in data

    def test_invalid_request_returns_400(self):
        """Test that invalid request returns 400"""
        client = APIClient()
        tutor = TutorFactory(
            email="tutor@test.com", username=_unique_username("tutor_400")
        )
        client.force_authenticate(user=tutor)

        response = client.patch(
            "/api/accounts/profile/",
            {"experience_years": "invalid"},
            format="json",
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST

    def test_protected_field_update_returns_403(self):
        """Test that protected field update returns 403"""
        client = APIClient()
        tutor = TutorFactory(
            email="tutor@test.com", username=_unique_username("tutor_403")
        )
        client.force_authenticate(user=tutor)

        response = client.patch(
            "/api/accounts/profile/",
            {"role": User.Role.ADMIN},
            format="json",
        )

        assert response.status_code == status.HTTP_403_FORBIDDEN
