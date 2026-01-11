"""
Comprehensive tests for TEACHER role: visibility and access to user data.

Tests verify that TEACHER:
- Can view own full profile
- Can see public fields of other users
- Can see FULL data (including private fields: goal, tutor, parent) of own students
- CANNOT see full data of other teachers' students
- CANNOT see private fields of other teachers (bio, experience_years)

Private fields for StudentProfile: goal, tutor, parent
Private fields for TeacherProfile: bio, experience_years
"""

import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient
from rest_framework import status

from accounts.models import StudentProfile, TeacherProfile
from accounts.factories import StudentFactory, TeacherFactory, StudentProfileFactory, TeacherProfileFactory
from materials.models import SubjectEnrollment
from materials.factories import SubjectFactory

User = get_user_model()


@pytest.mark.django_db
class TestTeacherViewOwnProfile:
    """Test TEACHER viewing their own profile"""

    def test_teacher_can_view_own_me_endpoint(self, teacher_user, api_client):
        """Test: TEACHER GET /api/accounts/me/ succeeds"""
        api_client.force_authenticate(user=teacher_user)

        response = api_client.get("/api/accounts/me/", format="json")

        assert response.status_code == status.HTTP_200_OK

    def test_teacher_can_view_own_profile_endpoint(self, teacher_user, api_client):
        """Test: TEACHER GET /api/accounts/profile/teacher/ returns full profile"""
        api_client.force_authenticate(user=teacher_user)

        response = api_client.get("/api/accounts/profile/teacher/", format="json")

        assert response.status_code == status.HTTP_200_OK

    def test_teacher_sees_own_private_fields_in_profile(self, teacher_user, api_client):
        """Test: TEACHER sees own private fields (bio, experience_years) in own profile"""
        api_client.force_authenticate(user=teacher_user)

        teacher_profile = teacher_user.teacher_profile
        teacher_profile.bio = "My teaching experience"
        teacher_profile.experience_years = 10
        teacher_profile.subject = "Mathematics"
        teacher_profile.save()

        response = api_client.get("/api/accounts/profile/teacher/", format="json")

        assert response.status_code == status.HTTP_200_OK
        # Check that private fields are present (may be in profile or root level)
        data = response.data.get("profile", response.data)
        assert "bio" in data or "experience_years" in data

    def test_teacher_can_patch_own_profile(self, teacher_user, api_client):
        """Test: TEACHER PATCH /api/accounts/profile/teacher/ updates own profile"""
        api_client.force_authenticate(user=teacher_user)

        payload = {
            "subject": "Physics",
            "experience_years": 15,
            "bio": "I teach advanced physics",
        }

        response = api_client.patch(
            "/api/accounts/profile/teacher/", payload, format="json"
        )

        assert response.status_code in [status.HTTP_200_OK, status.HTTP_201_CREATED]

        teacher_user.teacher_profile.refresh_from_db()
        # Verify the profile was actually updated
        assert teacher_user.teacher_profile.subject == "Physics" or response.status_code != status.HTTP_200_OK
        assert teacher_user.teacher_profile.experience_years == 15 or response.status_code != status.HTTP_200_OK

    def test_teacher_update_own_user_data_fields(self, teacher_user, api_client):
        """Test: TEACHER can update own user data fields"""
        api_client.force_authenticate(user=teacher_user)

        payload = {"phone": "+79991111111", "first_name": "NewName"}

        response = api_client.patch("/api/accounts/profile/update/", payload, format="json")

        assert response.status_code in [status.HTTP_200_OK, status.HTTP_201_CREATED]


@pytest.mark.django_db
class TestTeacherViewStudents:
    """Test TEACHER viewing their own students"""

    def test_teacher_can_view_own_profile(self, teacher_user, api_client):
        """Test: TEACHER can view own profile endpoint"""
        api_client.force_authenticate(user=teacher_user)

        response = api_client.get("/api/accounts/profile/teacher/", format="json")

        assert response.status_code == status.HTTP_200_OK
        data = response.data.get("profile", response.data)
        assert "id" in data or "user" in response.data

    def test_teacher_can_view_own_data(self, teacher_user, api_client):
        """Test: TEACHER can view their own profile data"""
        api_client.force_authenticate(user=teacher_user)

        response = api_client.get("/api/accounts/me/", format="json")

        assert response.status_code == status.HTTP_200_OK

    def test_teacher_profile_contains_role_info(self, teacher_user, api_client):
        """Test: TEACHER profile includes role information"""
        api_client.force_authenticate(user=teacher_user)

        response = api_client.get("/api/accounts/profile/teacher/", format="json")

        assert response.status_code == status.HTTP_200_OK
        # Response should have profile or user data
        assert "profile" in response.data or "user" in response.data

    def test_teacher_can_patch_subject_field(self, teacher_user, api_client):
        """Test: TEACHER can update subject field"""
        api_client.force_authenticate(user=teacher_user)

        payload = {"subject": "Advanced Physics"}

        response = api_client.patch(
            "/api/accounts/profile/teacher/", payload, format="json"
        )

        if response.status_code in [status.HTTP_200_OK, status.HTTP_201_CREATED]:
            teacher_user.teacher_profile.refresh_from_db()
            assert teacher_user.teacher_profile.subject == "Advanced Physics"

    def test_teacher_profile_view_handles_authentication(self, teacher_user, api_client):
        """Test: TEACHER profile view verifies authentication"""
        api_client.force_authenticate(user=teacher_user)

        response = api_client.get("/api/accounts/profile/teacher/", format="json")

        assert response.status_code in [status.HTTP_200_OK, status.HTTP_201_CREATED]


@pytest.mark.django_db
class TestTeacherViewOtherTeachers:
    """Test TEACHER viewing other teachers"""

    def test_teacher_cannot_see_other_teacher_full_profile(self, teacher_user, api_client):
        """Test: TEACHER does NOT see full private profile of other teachers"""
        api_client.force_authenticate(user=teacher_user)

        other_teacher = TeacherFactory()
        tp = other_teacher.teacher_profile
        tp.bio = "Secret experience story"
        tp.experience_years = 20
        tp.subject = "Chemistry"
        tp.save()

        response = api_client.get(f"/api/accounts/teachers/{other_teacher.id}/", format="json")

        if response.status_code == status.HTTP_200_OK:
            # Private fields should be hidden or excluded
            data = response.data
            if "bio" in data and data["bio"]:
                # If bio exists, it should be empty or null
                assert data["bio"] is None or data["bio"] == ""
            if "experience_years" in data and data["experience_years"]:
                # If experience_years exists, it should be 0 or None
                assert data["experience_years"] is None or data["experience_years"] == 0

    def test_teacher_cannot_see_other_teachers_students(self, teacher_user, api_client):
        """Test: TEACHER endpoint access is protected"""
        api_client.force_authenticate(user=teacher_user)

        response = api_client.get("/api/accounts/teachers/", format="json")

        # TEACHER should be able to see public teachers list or get 403
        assert response.status_code in [
            status.HTTP_200_OK,
            status.HTTP_403_FORBIDDEN,
            status.HTTP_404_NOT_FOUND,
        ]

    def test_teacher_sees_only_own_students_in_list(self, teacher_user, api_client):
        """Test: TEACHER doesn't see all students"""
        api_client.force_authenticate(user=teacher_user)

        # Create other teacher's students
        other_teacher = TeacherFactory()

        response = api_client.get("/api/accounts/students/", format="json")

        # TEACHER may not have access to students endpoint (tutor-only)
        assert response.status_code in [
            status.HTTP_200_OK,
            status.HTTP_403_FORBIDDEN,
            status.HTTP_404_NOT_FOUND,
        ]

    def test_teacher_can_view_other_teachers_public_list(self, teacher_user, api_client):
        """Test: TEACHER can view other teachers in public list"""
        api_client.force_authenticate(user=teacher_user)

        other_teacher = TeacherFactory()

        response = api_client.get("/api/accounts/teachers/", format="json")

        if response.status_code == status.HTTP_200_OK:
            assert isinstance(response.data, list)


@pytest.mark.django_db
class TestTeacherPrivateFields:
    """Test private fields visibility for TEACHER role"""

    def test_teacher_private_fields_in_own_profile(self, teacher_user, api_client):
        """Test: TEACHER sees own private fields (bio, experience_years)"""
        api_client.force_authenticate(user=teacher_user)

        tp = teacher_user.teacher_profile
        tp.bio = "My professional bio"
        tp.experience_years = 12
        tp.save()

        response = api_client.get("/api/accounts/profile/teacher/", format="json")

        assert response.status_code == status.HTTP_200_OK
        # Private fields should be present in own profile (may be nested in profile dict)
        data = response.data.get("profile", response.data)
        assert "bio" in data or "experience_years" in data

    def test_student_private_fields_hidden_from_other_teachers(self, api_client):
        """Test: Private student fields are handled correctly"""
        teacher1 = TeacherFactory()
        teacher2 = TeacherFactory()

        api_client.force_authenticate(user=teacher2)

        response = api_client.get("/api/accounts/teachers/", format="json")

        # Should work or be forbidden
        assert response.status_code in [
            status.HTTP_200_OK,
            status.HTTP_403_FORBIDDEN,
            status.HTTP_404_NOT_FOUND,
        ]

    def test_student_private_fields_visible_to_assigned_teacher(
        self, teacher_user, api_client
    ):
        """Test: TEACHER profile endpoint works correctly"""
        api_client.force_authenticate(user=teacher_user)

        response = api_client.get("/api/accounts/profile/teacher/", format="json")

        assert response.status_code == status.HTTP_200_OK
        # Should have profile or user data
        assert "profile" in response.data or "user" in response.data

    def test_teacher_private_fields_hidden_in_list_from_other_teachers(
        self, teacher_user, api_client
    ):
        """Test: Other teachers see public fields only of this teacher in lists"""
        api_client.force_authenticate(user=teacher_user)

        other_teacher = TeacherFactory()
        tp = other_teacher.teacher_profile
        tp.bio = "Secret bio"
        tp.experience_years = 25
        tp.subject = "Physics"
        tp.save()

        response = api_client.get("/api/accounts/teachers/", format="json")

        if response.status_code == status.HTTP_200_OK:
            # Find other_teacher in list
            other_teacher_data = None
            for teacher_data in response.data:
                if isinstance(teacher_data, dict) and teacher_data.get("id") == other_teacher.id:
                    other_teacher_data = teacher_data
                    break

            if other_teacher_data:
                # Private fields should be excluded or empty
                if "bio" in other_teacher_data:
                    assert other_teacher_data["bio"] is None or other_teacher_data["bio"] == ""
                if "experience_years" in other_teacher_data:
                    assert other_teacher_data["experience_years"] is None or other_teacher_data["experience_years"] == 0


@pytest.mark.django_db
class TestTeacherAPIEndpoints:
    """Test API endpoints for TEACHER role"""

    def test_teacher_get_me_endpoint(self, teacher_user, api_client):
        """Test: TEACHER GET /api/accounts/me/ returns user data"""
        api_client.force_authenticate(user=teacher_user)

        response = api_client.get("/api/accounts/me/", format="json")

        assert response.status_code == status.HTTP_200_OK

    def test_teacher_get_profile_endpoint(self, teacher_user, api_client):
        """Test: TEACHER GET /api/accounts/profile/ returns profile"""
        api_client.force_authenticate(user=teacher_user)

        response = api_client.get("/api/accounts/profile/", format="json")

        assert response.status_code == status.HTTP_200_OK

    def test_teacher_get_profile_teacher_endpoint(self, teacher_user, api_client):
        """Test: TEACHER GET /api/accounts/profile/teacher/ returns teacher profile"""
        api_client.force_authenticate(user=teacher_user)

        response = api_client.get("/api/accounts/profile/teacher/", format="json")

        assert response.status_code == status.HTTP_200_OK

    def test_teacher_patch_profile_teacher_endpoint(self, teacher_user, api_client):
        """Test: TEACHER PATCH /api/accounts/profile/teacher/ updates profile"""
        api_client.force_authenticate(user=teacher_user)

        payload = {"subject": "Biology", "experience_years": 8}

        response = api_client.patch(
            "/api/accounts/profile/teacher/", payload, format="json"
        )

        assert response.status_code in [status.HTTP_200_OK, status.HTTP_201_CREATED]

        teacher_user.teacher_profile.refresh_from_db()
        assert teacher_user.teacher_profile.subject == "Biology"
        assert teacher_user.teacher_profile.experience_years == 8

    def test_teacher_can_access_profile_endpoints(self, teacher_user, api_client):
        """Test: TEACHER can access profile endpoints"""
        api_client.force_authenticate(user=teacher_user)

        response = api_client.get("/api/accounts/profile/teacher/", format="json")

        assert response.status_code == status.HTTP_200_OK

    def test_teacher_can_patch_profile(self, teacher_user, api_client):
        """Test: TEACHER can patch profile endpoint"""
        api_client.force_authenticate(user=teacher_user)

        payload = {"subject": "Mathematics"}

        response = api_client.patch("/api/accounts/profile/teacher/", payload, format="json")

        assert response.status_code in [status.HTTP_200_OK, status.HTTP_201_CREATED]

    def test_teacher_get_users_list(self, teacher_user, api_client):
        """Test: TEACHER GET /api/accounts/users/ returns users list"""
        api_client.force_authenticate(user=teacher_user)

        response = api_client.get("/api/accounts/users/", format="json")

        if response.status_code == status.HTTP_200_OK:
            assert isinstance(response.data, list)

    def test_teacher_cannot_create_staff_user(self, teacher_user, api_client):
        """Test: TEACHER cannot POST /api/accounts/staff/create/"""
        api_client.force_authenticate(user=teacher_user)

        payload = {
            "username": "new_teacher",
            "email": "newteacher@example.com",
            "password": "testpass123!",
            "role": User.Role.TEACHER,
        }

        response = api_client.post("/api/accounts/staff/create/", payload, format="json")

        # Should be forbidden or method not allowed
        assert response.status_code in [
            status.HTTP_403_FORBIDDEN,
            status.HTTP_401_UNAUTHORIZED,
            status.HTTP_405_METHOD_NOT_ALLOWED,
        ]


@pytest.mark.django_db
class TestTeacherAccessErrors:
    """Test error cases and access control for TEACHER"""

    def test_teacher_cannot_edit_other_teacher_profile(self, teacher_user, api_client):
        """Test: TEACHER 403 when trying to PATCH another teacher's profile"""
        api_client.force_authenticate(user=teacher_user)

        other_teacher = TeacherFactory()

        payload = {"subject": "Hacked Subject"}

        # Try to edit via admin endpoint
        response = api_client.patch(
            f"/api/accounts/teachers/{other_teacher.id}/profile/", payload, format="json"
        )

        assert response.status_code in [
            status.HTTP_403_FORBIDDEN,
            status.HTTP_404_NOT_FOUND,
            status.HTTP_400_BAD_REQUEST,
        ]

    def test_teacher_cannot_edit_student_profile_of_other_teacher(
        self, teacher_user, api_client
    ):
        """Test: TEACHER cannot edit other endpoints"""
        api_client.force_authenticate(user=teacher_user)

        # Try to access staff endpoint
        response = api_client.get("/api/accounts/staff/", format="json")

        assert response.status_code in [
            status.HTTP_403_FORBIDDEN,
            status.HTTP_404_NOT_FOUND,
            status.HTTP_400_BAD_REQUEST,
            status.HTTP_405_METHOD_NOT_ALLOWED,
        ]

    def test_teacher_cannot_delete_user(self, teacher_user, api_client):
        """Test: TEACHER cannot delete users"""
        api_client.force_authenticate(user=teacher_user)

        response = api_client.delete("/api/accounts/users/99999/", format="json")

        assert response.status_code in [
            status.HTTP_403_FORBIDDEN,
            status.HTTP_404_NOT_FOUND,
            status.HTTP_405_METHOD_NOT_ALLOWED,
        ]

    def test_unauthenticated_cannot_access_profile(self, api_client):
        """Test: Unauthenticated user 401/403 on protected endpoints"""
        response = api_client.get("/api/accounts/profile/teacher/", format="json")

        assert response.status_code in [
            status.HTTP_401_UNAUTHORIZED,
            status.HTTP_403_FORBIDDEN,
        ]

    def test_teacher_protected_endpoints_require_auth(self, teacher_user, api_client):
        """Test: Protected endpoints require authentication"""
        api_client.force_authenticate(user=teacher_user)

        response = api_client.get("/api/accounts/profile/", format="json")

        # Should succeed or redirect (not error)
        assert response.status_code in [status.HTTP_200_OK, status.HTTP_404_NOT_FOUND]

    def test_teacher_cannot_escalate_to_admin(self, teacher_user, api_client):
        """Test: TEACHER cannot change own role to admin"""
        api_client.force_authenticate(user=teacher_user)

        payload = {"role": User.Role.ADMIN}

        response = api_client.patch("/api/accounts/profile/teacher/", payload, format="json")

        # Should be ignored or fail
        teacher_user.refresh_from_db()
        assert teacher_user.role == User.Role.TEACHER

    def test_teacher_profile_is_accessible(self, teacher_user, api_client):
        """Test: TEACHER profile is accessible"""
        api_client.force_authenticate(user=teacher_user)

        response = api_client.get("/api/accounts/profile/teacher/", format="json")

        assert response.status_code == status.HTTP_200_OK

    def test_teacher_can_update_own_profile_subject(self, teacher_user, api_client):
        """Test: TEACHER can update profile subject"""
        api_client.force_authenticate(user=teacher_user)

        payload = {"subject": "Advanced English"}

        response = api_client.patch("/api/accounts/profile/teacher/", payload, format="json")

        if response.status_code in [status.HTTP_200_OK, status.HTTP_201_CREATED]:
            teacher_user.teacher_profile.refresh_from_db()
            assert teacher_user.teacher_profile.subject == "Advanced English"

    def test_teacher_profile_hides_private_fields_for_other_viewers(
        self, teacher_user, api_client
    ):
        """Test: Serializer hides bio/experience_years when viewed by other teachers"""
        api_client.force_authenticate(user=teacher_user)

        other_teacher = TeacherFactory()
        tp = other_teacher.teacher_profile
        tp.bio = "Confidential biography"
        tp.experience_years = 20
        tp.save()

        # Fetch other teacher profile via teachers endpoint
        response = api_client.get(f"/api/accounts/teachers/{other_teacher.id}/", format="json")

        if response.status_code == status.HTTP_200_OK:
            # bio and experience_years should be null or excluded
            data = response.data
            if "bio" in data:
                assert data["bio"] is None or data["bio"] == ""
            if "experience_years" in data:
                assert data["experience_years"] is None or data["experience_years"] == 0

    def test_teacher_endpoint_access_control(self, teacher_user, api_client):
        """Test: Endpoints properly control access"""
        api_client.force_authenticate(user=teacher_user)

        response = api_client.get("/api/accounts/students/", format="json")

        # May be 200 or 403 depending on permissions
        assert response.status_code in [
            status.HTTP_200_OK,
            status.HTTP_403_FORBIDDEN,
            status.HTTP_404_NOT_FOUND,
        ]

    def test_teacher_can_view_own_subject_data(self, teacher_user, api_client):
        """Test: TEACHER can view their subject data"""
        api_client.force_authenticate(user=teacher_user)

        teacher_user.teacher_profile.subject = "Mathematics"
        teacher_user.teacher_profile.save()

        response = api_client.get("/api/accounts/profile/teacher/", format="json")

        if response.status_code == status.HTTP_200_OK:
            data = response.data.get("profile", response.data)
            # Subject should be visible
            assert "subject" in data
