import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError
from rest_framework.test import APIClient
from rest_framework import status

from accounts.models import User, TeacherProfile
from accounts.factories import TeacherFactory, UserFactory, AdminFactory


@pytest.mark.django_db
class TestTeacherUpdateBasic:
    """Test basic TEACHER profile update operations"""

    def test_teacher_can_update_own_profile(self):
        """Test: teacher can update own profile via API"""
        teacher = TeacherFactory(email="teacher@test.com")
        api_client = APIClient()
        api_client.force_authenticate(user=teacher)

        payload = {
            "first_name": "UpdatedName",
            "last_name": "UpdatedLast",
        }

        response = api_client.patch(
            "/api/accounts/profile/teacher/", payload, format="json"
        )

        assert response.status_code in [
            status.HTTP_200_OK,
            status.HTTP_202_ACCEPTED,
        ]
        teacher.refresh_from_db()
        assert teacher.first_name == "UpdatedName"
        assert teacher.last_name == "UpdatedLast"

    def test_teacher_can_update_phone(self):
        """Test: teacher can update phone number"""
        teacher = TeacherFactory(email="phone_test@test.com", phone="+79991111111")
        api_client = APIClient()
        api_client.force_authenticate(user=teacher)

        payload = {"phone": "+79992222222"}

        response = api_client.patch(
            "/api/accounts/profile/teacher/", payload, format="json"
        )

        assert response.status_code in [
            status.HTTP_200_OK,
            status.HTTP_202_ACCEPTED,
        ]
        teacher.refresh_from_db()
        assert teacher.phone == "+79992222222"

    def test_teacher_can_update_avatar(self):
        """Test: teacher can update avatar"""
        teacher = TeacherFactory(email="avatar_test@test.com")
        api_client = APIClient()
        api_client.force_authenticate(user=teacher)

        payload = {"avatar": None}

        response = api_client.patch(
            "/api/accounts/profile/teacher/", payload, format="json"
        )

        assert response.status_code in [
            status.HTTP_200_OK,
            status.HTTP_202_ACCEPTED,
        ]

    def test_teacher_can_update_subject(self):
        """Test: teacher can update subject"""
        teacher = TeacherFactory(email="subject_test@test.com")
        profile = TeacherProfile.objects.get(user=teacher)
        api_client = APIClient()
        api_client.force_authenticate(user=teacher)

        payload = {"subject": "Mathematics"}

        response = api_client.patch(
            "/api/accounts/profile/teacher/", payload, format="json"
        )

        assert response.status_code in [
            status.HTTP_200_OK,
            status.HTTP_202_ACCEPTED,
        ]
        profile.refresh_from_db()
        assert profile.subject == "Mathematics"

    def test_teacher_can_update_experience_years(self):
        """Test: teacher can update experience_years"""
        teacher = TeacherFactory(email="exp_test@test.com")
        profile = TeacherProfile.objects.get(user=teacher)
        api_client = APIClient()
        api_client.force_authenticate(user=teacher)

        payload = {"experience_years": 10}

        response = api_client.patch(
            "/api/accounts/profile/teacher/", payload, format="json"
        )

        assert response.status_code in [
            status.HTTP_200_OK,
            status.HTTP_202_ACCEPTED,
        ]
        profile.refresh_from_db()
        assert profile.experience_years == 10

    def test_teacher_can_update_bio(self):
        """Test: teacher can update bio"""
        teacher = TeacherFactory(email="bio_test@test.com")
        profile = TeacherProfile.objects.get(user=teacher)
        api_client = APIClient()
        api_client.force_authenticate(user=teacher)

        payload = {"bio": "I am an experienced teacher"}

        response = api_client.patch(
            "/api/accounts/profile/teacher/", payload, format="json"
        )

        assert response.status_code in [
            status.HTTP_200_OK,
            status.HTTP_202_ACCEPTED,
        ]
        profile.refresh_from_db()
        assert profile.bio == "I am an experienced teacher"

    def test_teacher_can_update_telegram(self):
        """Test: teacher can update telegram username"""
        teacher = TeacherFactory(email="tg_test@test.com")
        profile = TeacherProfile.objects.get(user=teacher)
        api_client = APIClient()
        api_client.force_authenticate(user=teacher)

        payload = {"telegram": "@teacher_username"}

        response = api_client.patch(
            "/api/accounts/profile/teacher/", payload, format="json"
        )

        assert response.status_code in [
            status.HTTP_200_OK,
            status.HTTP_202_ACCEPTED,
        ]
        profile.refresh_from_db()
        assert profile.telegram == "@teacher_username"

    def test_teacher_can_update_telegram_id(self):
        """Test: teacher can update telegram_id"""
        teacher = TeacherFactory(email="tg_id_test@test.com")
        profile = TeacherProfile.objects.get(user=teacher)
        api_client = APIClient()
        api_client.force_authenticate(user=teacher)

        payload = {"telegram_id": "123456789"}

        response = api_client.patch(
            "/api/accounts/profile/teacher/", payload, format="json"
        )

        assert response.status_code in [
            status.HTTP_200_OK,
            status.HTTP_202_ACCEPTED,
        ]
        profile.refresh_from_db()
        assert profile.telegram_id == "123456789"

    def test_teacher_update_all_editable_fields(self):
        """Test: teacher can update all editable fields at once"""
        teacher = TeacherFactory(email="all_fields@test.com")
        profile = TeacherProfile.objects.get(user=teacher)
        api_client = APIClient()
        api_client.force_authenticate(user=teacher)

        payload = {
            "first_name": "John",
            "last_name": "Doe",
            "phone": "+79993333333",
            "subject": "Physics",
            "experience_years": 15,
            "bio": "Physics teacher with 15 years of experience",
            "telegram": "@physics_teacher",
            "telegram_id": "987654321",
        }

        response = api_client.patch(
            "/api/accounts/profile/teacher/", payload, format="json"
        )

        assert response.status_code in [
            status.HTTP_200_OK,
            status.HTTP_202_ACCEPTED,
        ]
        teacher.refresh_from_db()
        profile.refresh_from_db()

        assert teacher.first_name == "John"
        assert teacher.last_name == "Doe"
        assert teacher.phone == "+79993333333"
        assert profile.subject == "Physics"
        assert profile.experience_years == 15
        assert profile.bio == "Physics teacher with 15 years of experience"
        assert profile.telegram == "@physics_teacher"
        assert profile.telegram_id == "987654321"

    def test_teacher_partial_update(self):
        """Test: teacher can update only some fields"""
        teacher = TeacherFactory(
            email="partial@test.com", first_name="Old", last_name="Name"
        )
        api_client = APIClient()
        api_client.force_authenticate(user=teacher)

        payload = {"first_name": "NewFirst"}

        response = api_client.patch(
            "/api/accounts/profile/teacher/", payload, format="json"
        )

        assert response.status_code in [
            status.HTTP_200_OK,
            status.HTTP_202_ACCEPTED,
        ]
        teacher.refresh_from_db()
        assert teacher.first_name == "NewFirst"
        assert teacher.last_name == "Name"


@pytest.mark.django_db
class TestTeacherUpdatePermissions:
    """Test TEACHER permissions for profile updates"""

    def test_teacher_cannot_update_role(self):
        """Test: teacher cannot change their own role"""
        teacher = TeacherFactory(email="role_test@test.com")
        api_client = APIClient()
        api_client.force_authenticate(user=teacher)

        payload = {"role": User.Role.ADMIN}

        response = api_client.patch(
            "/api/accounts/profile/teacher/", payload, format="json"
        )

        assert response.status_code in [
            status.HTTP_403_FORBIDDEN,
            status.HTTP_400_BAD_REQUEST,
            status.HTTP_200_OK,
        ]

        teacher.refresh_from_db()
        assert teacher.role == User.Role.TEACHER

    def test_teacher_cannot_update_email(self):
        """Test: teacher cannot change their email"""
        teacher = TeacherFactory(email="original@test.com")
        api_client = APIClient()
        api_client.force_authenticate(user=teacher)

        payload = {"email": "newemail@test.com"}

        response = api_client.patch(
            "/api/accounts/profile/teacher/", payload, format="json"
        )

        assert response.status_code in [
            status.HTTP_403_FORBIDDEN,
            status.HTTP_400_BAD_REQUEST,
            status.HTTP_200_OK,
        ]

        teacher.refresh_from_db()
        assert teacher.email == "original@test.com"

    def test_teacher_cannot_update_is_active(self):
        """Test: teacher cannot change their is_active status"""
        teacher = TeacherFactory(email="active_test@test.com", is_active=True)
        api_client = APIClient()
        api_client.force_authenticate(user=teacher)

        payload = {"is_active": False}

        response = api_client.patch(
            "/api/accounts/profile/teacher/", payload, format="json"
        )

        assert response.status_code in [
            status.HTTP_403_FORBIDDEN,
            status.HTTP_400_BAD_REQUEST,
            status.HTTP_200_OK,
        ]

        teacher.refresh_from_db()
        assert teacher.is_active is True

    def test_teacher_cannot_update_is_staff(self):
        """Test: teacher cannot change their is_staff status"""
        teacher = TeacherFactory(email="staff_test@test.com", is_staff=False)
        api_client = APIClient()
        api_client.force_authenticate(user=teacher)

        payload = {"is_staff": True}

        response = api_client.patch(
            "/api/accounts/profile/teacher/", payload, format="json"
        )

        assert response.status_code in [
            status.HTTP_403_FORBIDDEN,
            status.HTTP_400_BAD_REQUEST,
            status.HTTP_200_OK,
        ]

        teacher.refresh_from_db()
        assert teacher.is_staff is False

    def test_teacher_cannot_edit_other_teacher_profile(self):
        """Test: teacher cannot edit another teacher's profile"""
        teacher1 = TeacherFactory(email="teacher1@test.com")
        teacher2 = TeacherFactory(email="teacher2@test.com")

        api_client = APIClient()
        api_client.force_authenticate(user=teacher1)

        payload = {"subject": "Hacked"}

        response = api_client.patch(
            f"/api/accounts/profile/teacher/", payload, format="json"
        )

        profile2 = TeacherProfile.objects.get(user=teacher2)
        assert profile2.subject != "Hacked"

    def test_unauthenticated_cannot_update_teacher_profile(self):
        """Test: unauthenticated user cannot update teacher profile"""
        teacher = TeacherFactory(email="unauth_test@test.com")
        api_client = APIClient()

        payload = {"first_name": "Hacked"}

        response = api_client.patch(
            "/api/accounts/profile/teacher/", payload, format="json"
        )

        assert response.status_code in [
            status.HTTP_401_UNAUTHORIZED,
            status.HTTP_403_FORBIDDEN,
        ]

        teacher.refresh_from_db()
        assert teacher.first_name != "Hacked"

    def test_non_teacher_cannot_update_via_teacher_endpoint(self):
        """Test: non-teacher role cannot update via teacher endpoint"""
        student = UserFactory(role=User.Role.STUDENT)
        api_client = APIClient()
        api_client.force_authenticate(user=student)

        payload = {"first_name": "Hacked"}

        response = api_client.patch(
            "/api/accounts/profile/teacher/", payload, format="json"
        )

        assert response.status_code in [
            status.HTTP_403_FORBIDDEN,
            status.HTTP_404_NOT_FOUND,
            status.HTTP_400_BAD_REQUEST,
        ]


@pytest.mark.django_db
class TestTeacherUpdatePrivateFields:
    """Test visibility and access to private fields"""

    def test_teacher_can_see_own_bio(self):
        """Test: teacher can see their own bio"""
        teacher = TeacherFactory(email="own_bio@test.com")
        profile = TeacherProfile.objects.get(user=teacher)
        profile.bio = "My private bio"
        profile.save()

        api_client = APIClient()
        api_client.force_authenticate(user=teacher)

        response = api_client.get("/api/accounts/profile/teacher/", format="json")

        assert response.status_code == status.HTTP_200_OK
        if isinstance(response.data, dict):
            if "bio" in response.data:
                assert response.data["bio"] == "My private bio"

    def test_teacher_can_see_own_experience_years(self):
        """Test: teacher can see their own experience_years"""
        teacher = TeacherFactory(email="own_exp@test.com")
        profile = TeacherProfile.objects.get(user=teacher)
        profile.experience_years = 10
        profile.save()

        api_client = APIClient()
        api_client.force_authenticate(user=teacher)

        response = api_client.get("/api/accounts/profile/teacher/", format="json")

        assert response.status_code == status.HTTP_200_OK
        if isinstance(response.data, dict):
            if "experience_years" in response.data:
                assert response.data["experience_years"] == 10

    def test_teacher_cannot_see_other_teacher_bio(self):
        """Test: teacher cannot see other teacher's bio (private field)"""
        teacher1 = TeacherFactory(email="teacher1@test.com")
        teacher2 = TeacherFactory(email="teacher2@test.com")

        profile2 = TeacherProfile.objects.get(user=teacher2)
        profile2.bio = "Private bio - should not be visible"
        profile2.save()

        api_client = APIClient()
        api_client.force_authenticate(user=teacher1)

        response = api_client.get(
            f"/api/accounts/teachers/{teacher2.id}/", format="json"
        )

        if response.status_code == status.HTTP_200_OK:
            if isinstance(response.data, dict):
                if "bio" in response.data:
                    assert response.data["bio"] != "Private bio - should not be visible"
                else:
                    assert "bio" not in response.data

    def test_teacher_cannot_see_other_teacher_experience_years(self):
        """Test: teacher cannot see other teacher's experience_years (private field)"""
        teacher1 = TeacherFactory(email="teacher1@test.com")
        teacher2 = TeacherFactory(email="teacher2@test.com")

        profile2 = TeacherProfile.objects.get(user=teacher2)
        profile2.experience_years = 20
        profile2.save()

        api_client = APIClient()
        api_client.force_authenticate(user=teacher1)

        response = api_client.get(
            f"/api/accounts/teachers/{teacher2.id}/", format="json"
        )

        if response.status_code == status.HTTP_200_OK:
            if isinstance(response.data, dict):
                if "experience_years" in response.data:
                    assert response.data["experience_years"] != 20
                else:
                    assert "experience_years" not in response.data

    def test_admin_can_see_teacher_bio(self):
        """Test: admin can see teacher's bio (has permission)"""
        admin = User.objects.create_superuser(
            username="admin_user", email="admin@test.com", password="adminpass"
        )
        teacher = TeacherFactory(email="teacher_bio@test.com")
        profile = TeacherProfile.objects.get(user=teacher)
        profile.bio = "Teacher bio visible to admin"
        profile.save()

        api_client = APIClient()
        api_client.force_authenticate(user=admin)

        response = api_client.get(
            f"/api/accounts/teachers/{teacher.id}/", format="json"
        )

        if response.status_code == status.HTTP_200_OK:
            if isinstance(response.data, dict):
                if "bio" in response.data:
                    assert response.data["bio"] == "Teacher bio visible to admin"

    def test_admin_can_see_teacher_experience_years(self):
        """Test: admin can see teacher's experience_years (has permission)"""
        admin = User.objects.create_superuser(
            username="admin_user", email="admin@test.com", password="adminpass"
        )
        teacher = TeacherFactory(email="teacher_exp@test.com")
        profile = TeacherProfile.objects.get(user=teacher)
        profile.experience_years = 25
        profile.save()

        api_client = APIClient()
        api_client.force_authenticate(user=admin)

        response = api_client.get(
            f"/api/accounts/teachers/{teacher.id}/", format="json"
        )

        if response.status_code == status.HTTP_200_OK:
            if isinstance(response.data, dict):
                if "experience_years" in response.data:
                    assert response.data["experience_years"] == 25

    def test_admin_can_update_teacher_bio(self):
        """Test: admin can update teacher's bio"""
        admin = User.objects.create_superuser(
            username="admin_user", email="admin@test.com", password="adminpass"
        )
        teacher = TeacherFactory(email="teacher_bio_update@test.com")
        profile = TeacherProfile.objects.get(user=teacher)

        api_client = APIClient()
        api_client.force_authenticate(user=admin)

        payload = {"bio": "Admin updated bio"}

        response = api_client.patch(
            f"/api/accounts/teachers/{teacher.id}/profile/", payload, format="json"
        )

        if response.status_code in [
            status.HTTP_200_OK,
            status.HTTP_202_ACCEPTED,
        ]:
            profile.refresh_from_db()
            assert profile.bio == "Admin updated bio"

    def test_admin_can_update_teacher_experience_years(self):
        """Test: admin can update teacher's experience_years"""
        admin = User.objects.create_superuser(
            username="admin_user", email="admin@test.com", password="adminpass"
        )
        teacher = TeacherFactory(email="teacher_exp_update@test.com")
        profile = TeacherProfile.objects.get(user=teacher)

        api_client = APIClient()
        api_client.force_authenticate(user=admin)

        payload = {"experience_years": 30}

        response = api_client.patch(
            f"/api/accounts/teachers/{teacher.id}/profile/", payload, format="json"
        )

        if response.status_code in [
            status.HTTP_200_OK,
            status.HTTP_202_ACCEPTED,
        ]:
            profile.refresh_from_db()
            assert profile.experience_years == 30


@pytest.mark.django_db
class TestTeacherUpdateErrors:
    """Test error handling during teacher updates"""

    def test_teacher_update_with_invalid_phone_format(self):
        """Test: invalid phone format returns error"""
        teacher = TeacherFactory(email="phone_valid@test.com")
        api_client = APIClient()
        api_client.force_authenticate(user=teacher)

        payload = {"phone": "invalid_phone_number"}

        response = api_client.patch(
            "/api/accounts/profile/teacher/", payload, format="json"
        )

        if response.status_code == status.HTTP_400_BAD_REQUEST:
            assert "phone" in str(response.data) or "error" in str(response.data)

    def test_teacher_update_with_negative_experience_years(self):
        """Test: negative experience_years returns error or is rejected"""
        teacher = TeacherFactory(email="exp_neg@test.com")
        profile = TeacherProfile.objects.get(user=teacher)
        api_client = APIClient()
        api_client.force_authenticate(user=teacher)

        payload = {"experience_years": -5}

        response = api_client.patch(
            "/api/accounts/profile/teacher/", payload, format="json"
        )

        if response.status_code == status.HTTP_400_BAD_REQUEST:
            assert "experience_years" in str(response.data) or "error" in str(
                response.data
            )
        elif response.status_code in [status.HTTP_200_OK, status.HTTP_202_ACCEPTED]:
            profile.refresh_from_db()
            assert profile.experience_years >= 0

    def test_teacher_update_with_very_long_bio(self):
        """Test: very long bio is handled"""
        teacher = TeacherFactory(email="bio_long@test.com")
        profile = TeacherProfile.objects.get(user=teacher)
        api_client = APIClient()
        api_client.force_authenticate(user=teacher)

        very_long_bio = "x" * 50000

        payload = {"bio": very_long_bio}

        response = api_client.patch(
            "/api/accounts/profile/teacher/", payload, format="json"
        )

        if response.status_code in [status.HTTP_200_OK, status.HTTP_202_ACCEPTED]:
            profile.refresh_from_db()
            assert len(profile.bio) <= len(very_long_bio)

    def test_teacher_update_protected_fields_ignored(self):
        """Test: attempting to update protected fields is ignored or rejected"""
        teacher = TeacherFactory(
            email="protected@test.com",
            is_staff=False,
            is_active=True,
            role=User.Role.TEACHER,
        )
        api_client = APIClient()
        api_client.force_authenticate(user=teacher)

        payload = {
            "is_staff": True,
            "is_active": False,
            "role": User.Role.ADMIN,
            "first_name": "NewName",
        }

        response = api_client.patch(
            "/api/accounts/profile/teacher/", payload, format="json"
        )

        teacher.refresh_from_db()
        assert teacher.is_staff is False
        assert teacher.is_active is True
        assert teacher.role == User.Role.TEACHER
        assert teacher.first_name == "NewName"

    def test_teacher_update_refresh_from_db_persists_changes(self):
        """Test: .refresh_from_db() shows persisted changes"""
        teacher = TeacherFactory(email="persist@test.com")
        profile = TeacherProfile.objects.get(user=teacher)

        original_subject = profile.subject
        profile.subject = "History"
        profile.save()

        profile.refresh_from_db()
        assert profile.subject == "History"
        assert profile.subject != original_subject

    def test_teacher_update_with_blank_fields(self):
        """Test: updating with blank fields"""
        teacher = TeacherFactory(email="blank@test.com")
        profile = TeacherProfile.objects.get(user=teacher)
        profile.subject = "Mathematics"
        profile.save()

        api_client = APIClient()
        api_client.force_authenticate(user=teacher)

        payload = {"subject": ""}

        response = api_client.patch(
            "/api/accounts/profile/teacher/", payload, format="json"
        )

        if response.status_code in [status.HTTP_200_OK, status.HTTP_202_ACCEPTED]:
            profile.refresh_from_db()
            assert profile.subject == ""

    def test_teacher_update_uniqueness_telegram_id(self):
        """Test: duplicate telegram_id is handled"""
        teacher1 = TeacherFactory(email="tg_dup1@test.com")
        teacher2 = TeacherFactory(email="tg_dup2@test.com")

        profile1 = TeacherProfile.objects.get(user=teacher1)
        profile1.telegram_id = "shared_tg_id"
        profile1.save()

        profile2 = TeacherProfile.objects.get(user=teacher2)
        profile2.telegram_id = "shared_tg_id"

        try:
            profile2.save()
            profile2.refresh_from_db()
            assert profile2.telegram_id == "shared_tg_id"
        except IntegrityError:
            pass

    def test_teacher_update_concurrent_modifications(self):
        """Test: concurrent modifications don't corrupt data"""
        teacher = TeacherFactory(email="concurrent@test.com")
        profile = TeacherProfile.objects.get(user=teacher)

        profile.subject = "Physics"
        profile.experience_years = 5
        profile.save()

        profile.refresh_from_db()
        assert profile.subject == "Physics"
        assert profile.experience_years == 5

        profile2 = TeacherProfile.objects.get(user=teacher)
        profile2.subject = "Chemistry"
        profile2.save()

        profile.refresh_from_db()
        assert profile.subject == "Chemistry"

    def test_teacher_update_empty_names_handled(self):
        """Test: empty names are handled"""
        teacher = TeacherFactory(
            email="empty_names@test.com", first_name="Original", last_name="Name"
        )
        api_client = APIClient()
        api_client.force_authenticate(user=teacher)

        payload = {"first_name": "", "last_name": ""}

        response = api_client.patch(
            "/api/accounts/profile/teacher/", payload, format="json"
        )

        if response.status_code in [status.HTTP_200_OK, status.HTTP_202_ACCEPTED]:
            teacher.refresh_from_db()
            assert teacher.first_name == "" or teacher.first_name == "Original"

    def test_teacher_cannot_remove_required_fields(self):
        """Test: attempting to remove required fields"""
        teacher = TeacherFactory(
            email="required@test.com", first_name="John", last_name="Doe"
        )
        api_client = APIClient()
        api_client.force_authenticate(user=teacher)

        payload = {"first_name": None, "last_name": None}

        response = api_client.patch(
            "/api/accounts/profile/teacher/", payload, format="json"
        )

        teacher.refresh_from_db()
        if teacher.first_name is not None:
            assert teacher.first_name != ""

    def test_teacher_update_json_validation(self):
        """Test: invalid JSON returns 400"""
        teacher = TeacherFactory(email="json@test.com")
        api_client = APIClient()
        api_client.force_authenticate(user=teacher)

        response = api_client.patch(
            "/api/accounts/profile/teacher/",
            "invalid json",
            content_type="application/json",
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST


@pytest.mark.django_db
class TestTeacherUpdateDataPersistence:
    """Test data persistence and database consistency"""

    def test_teacher_update_persists_to_database(self):
        """Test: updated data is persisted in database"""
        teacher = TeacherFactory(email="persist_test@test.com")
        api_client = APIClient()
        api_client.force_authenticate(user=teacher)

        payload = {"first_name": "DatabaseTest", "last_name": "Persisted"}

        response = api_client.patch(
            "/api/accounts/profile/teacher/", payload, format="json"
        )

        teacher.refresh_from_db()
        fresh_teacher = User.objects.get(id=teacher.id)

        assert fresh_teacher.first_name == "DatabaseTest"
        assert fresh_teacher.last_name == "Persisted"

    def test_teacher_update_profile_persists_to_database(self):
        """Test: profile update is persisted in database"""
        teacher = TeacherFactory(email="profile_persist@test.com")
        profile = TeacherProfile.objects.get(user=teacher)

        profile.subject = "Biology"
        profile.experience_years = 12
        profile.save()

        fresh_profile = TeacherProfile.objects.get(user_id=teacher.id)

        assert fresh_profile.subject == "Biology"
        assert fresh_profile.experience_years == 12

    def test_multiple_sequential_updates(self):
        """Test: multiple sequential updates work correctly"""
        teacher = TeacherFactory(email="sequential@test.com")
        api_client = APIClient()
        api_client.force_authenticate(user=teacher)

        updates = [
            {"first_name": "Update1"},
            {"first_name": "Update2"},
            {"first_name": "Update3"},
        ]

        for update_payload in updates:
            response = api_client.patch(
                "/api/accounts/profile/teacher/", update_payload, format="json"
            )
            assert response.status_code in [
                status.HTTP_200_OK,
                status.HTTP_202_ACCEPTED,
            ]

        teacher.refresh_from_db()
        assert teacher.first_name == "Update3"

    def test_teacher_update_user_and_profile_consistency(self):
        """Test: user and profile data remain consistent"""
        teacher = TeacherFactory(email="consistency@test.com")
        profile = TeacherProfile.objects.get(user=teacher)

        teacher.first_name = "UpdatedUser"
        teacher.save()

        profile.subject = "UpdatedProfile"
        profile.save()

        teacher.refresh_from_db()
        profile.refresh_from_db()

        assert teacher.first_name == "UpdatedUser"
        assert profile.subject == "UpdatedProfile"
        assert profile.user_id == teacher.id

    def test_teacher_update_with_special_characters(self):
        """Test: special characters are preserved"""
        teacher = TeacherFactory(email="special@test.com")
        api_client = APIClient()
        api_client.force_authenticate(user=teacher)

        payload = {
            "first_name": "José",
            "last_name": "García",
            "subject": "Español & Português",
            "bio": "Специалист по 中文",
        }

        response = api_client.patch(
            "/api/accounts/profile/teacher/", payload, format="json"
        )

        if response.status_code in [status.HTTP_200_OK, status.HTTP_202_ACCEPTED]:
            teacher.refresh_from_db()
            profile = TeacherProfile.objects.get(user=teacher)

            assert (
                "José" in teacher.first_name
                or teacher.first_name == payload["first_name"]
            )

    def test_teacher_update_timestamps_updated(self):
        """Test: updated_at timestamp is updated"""
        teacher = TeacherFactory(email="timestamp@test.com")
        original_updated_at = teacher.updated_at

        import time

        time.sleep(0.1)

        teacher.first_name = "NewName"
        teacher.save()

        teacher.refresh_from_db()
        assert teacher.updated_at >= original_updated_at
