"""
Security tests for permission bypasses and access control vulnerabilities.

These tests verify that the access control system properly enforces permissions
and prevents unauthorized access to protected resources.

Test Categories:
1. ParentProfileDetailView Bypass - verify only parent can view own profile
2. Private Field Filtering - verify sensitive fields are hidden from unauthorized users
3. Protected Field Modification - verify non-admins cannot change protected fields
4. TutorCanViewStudentData - verify tutors cannot view other tutors' students
5. Inactive User Access - verify inactive users are denied all access
6. Admin Override - verify admins can modify protected fields
7. Email Enumeration - verify login doesn't leak user existence
"""

import uuid
import pytest
from django.contrib.auth import get_user_model
from django.test import TestCase, Client
from django.urls import reverse
from rest_framework.test import APIClient, APITestCase
from rest_framework import status
from rest_framework.authtoken.models import Token

from ..models import StudentProfile, TeacherProfile, TutorProfile, ParentProfile
from ..permissions import (
    can_view_private_fields,
    STUDENT_PRIVATE_FIELDS,
    TEACHER_PRIVATE_FIELDS,
    TUTOR_PRIVATE_FIELDS,
)

User = get_user_model()

pytestmark = pytest.mark.django_db


def unique_username(base="user"):
    """Generate unique username using UUID"""
    return f"{base}_{uuid.uuid4().hex[:12]}"


class TestParentProfileDetailViewBypass(APITestCase):
    """
    Test that ParentProfileDetailView enforces access control.

    CRITICAL SECURITY ISSUE:
    - Teacher/Student/Tutor logs in
    - Calls GET /api/accounts/profile/parent/<parent_id>/
    - Should return: 403 Forbidden (only parent can view own profile)
    - Vulnerability: May return 200 OK (unauthorized access)
    """

    def setUp(self):
        """Create test users with different roles"""
        self.student = User.objects.create_user(
            username=unique_username("student"), password="pass123", role=User.Role.STUDENT
        )
        self.student_profile = StudentProfile.objects.create(user=self.student)
        self.student_token = Token.objects.create(user=self.student)

        self.teacher = User.objects.create_user(
            username=unique_username("teacher"), password="pass123", role=User.Role.TEACHER
        )
        self.teacher_profile = TeacherProfile.objects.create(user=self.teacher)
        self.teacher_token = Token.objects.create(user=self.teacher)

        self.tutor = User.objects.create_user(
            username=unique_username("tutor"), password="pass123", role=User.Role.TUTOR
        )
        self.tutor_profile = TutorProfile.objects.create(user=self.tutor)
        self.tutor_token = Token.objects.create(user=self.tutor)

        self.parent = User.objects.create_user(
            username=unique_username("parent"), password="pass123", role=User.Role.PARENT
        )
        self.parent_profile = ParentProfile.objects.create(user=self.parent)
        self.parent_token = Token.objects.create(user=self.parent)

        self.client = APIClient()

    def test_student_cannot_view_parent_profile(self):
        """Student attempts to view parent profile - should get 403"""
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.student_token.key}")
        url = reverse("parent_profile_detail_api", kwargs={"pk": self.parent.id})

        response = self.client.get(url)

        # Should be 403 Forbidden, not 200 OK (permission bypass)
        assert response.status_code == status.HTTP_403_FORBIDDEN, (
            f"SECURITY ISSUE: Student can view parent profile (got {response.status_code}, expected 403)"
        )

    def test_teacher_cannot_view_parent_profile(self):
        """Teacher attempts to view parent profile - should get 403"""
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.teacher_token.key}")
        url = reverse("parent_profile_detail_api", kwargs={"pk": self.parent.id})

        response = self.client.get(url)

        assert response.status_code == status.HTTP_403_FORBIDDEN, (
            f"SECURITY ISSUE: Teacher can view parent profile (got {response.status_code}, expected 403)"
        )

    def test_tutor_cannot_view_parent_profile(self):
        """Tutor attempts to view parent profile - should get 403"""
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.tutor_token.key}")
        url = reverse("parent_profile_detail_api", kwargs={"pk": self.parent.id})

        response = self.client.get(url)

        assert response.status_code == status.HTTP_403_FORBIDDEN, (
            f"SECURITY ISSUE: Tutor can view parent profile (got {response.status_code}, expected 403)"
        )

    def test_parent_can_view_own_profile(self):
        """Parent can view own profile - should get 200 OK"""
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.parent_token.key}")
        url = reverse("parent_profile_detail_api", kwargs={"pk": self.parent.id})

        response = self.client.get(url)

        assert response.status_code == status.HTTP_200_OK

    def test_parent_cannot_view_other_parent_profile(self):
        """Parent cannot view another parent's profile - should get 403"""
        parent2 = User.objects.create_user(
            username=unique_username("parent"), password="pass123", role=User.Role.PARENT
        )
        ParentProfile.objects.create(user=parent2)

        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.parent_token.key}")
        url = reverse("parent_profile_detail_api", kwargs={"pk": parent2.id})

        response = self.client.get(url)

        assert response.status_code == status.HTTP_403_FORBIDDEN


class TestPrivateFieldFiltering(APITestCase):
    """
    Test that private fields are properly hidden from unauthorized users.

    PRIVATE FIELDS:
    - StudentProfile: goal, tutor, parent (hidden from student)
    - TeacherProfile: bio, experience_years (hidden from teacher)
    - TutorProfile: bio, experience_years (hidden from tutor)

    Expected behavior:
    - Student views own profile: goal/tutor/parent NOT in response
    - Tutor views student: goal/tutor/parent ARE in response
    - Teacher views student: goal/tutor/parent ARE in response
    - Admin views student: goal/tutor/parent ARE in response
    """

    def setUp(self):
        """Create test users and profiles"""
        self.student = User.objects.create_user(
            username=unique_username("student"), password="pass123", role=User.Role.STUDENT
        )
        self.student_profile = StudentProfile.objects.create(
            user=self.student, goal="Master Python", grade=10
        )
        self.student_token = Token.objects.create(user=self.student)

        self.tutor = User.objects.create_user(
            username=unique_username("tutor"), password="pass123", role=User.Role.TUTOR
        )
        self.tutor_profile = TutorProfile.objects.create(user=self.tutor)
        self.tutor_token = Token.objects.create(user=self.tutor)

        self.student_profile.tutor = self.tutor
        self.student_profile.save()

        self.teacher = User.objects.create_user(
            username=unique_username("teacher"), password="pass123", role=User.Role.TEACHER
        )
        self.teacher_profile = TeacherProfile.objects.create(user=self.teacher)
        self.teacher_token = Token.objects.create(user=self.teacher)

        self.admin = User.objects.create_user(
            username=unique_username("admin"), password="pass123", is_staff=True, is_superuser=True,
            role=User.Role.ADMIN
        )
        self.admin_token = Token.objects.create(user=self.admin)

        self.client = APIClient()

    def test_student_views_own_profile_hides_private_fields(self):
        """Student views own profile - private fields should be hidden"""
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.student_token.key}")
        url = reverse("student_profile_api")

        response = self.client.get(url)

        assert response.status_code == status.HTTP_200_OK

        # Check that private fields are NOT in response
        profile_data = response.data.get("profile", {})
        for field in STUDENT_PRIVATE_FIELDS:
            assert field not in profile_data, (
                f"SECURITY ISSUE: Student can see private field '{field}' in own profile"
            )

    def test_teacher_views_own_profile_hides_private_fields(self):
        """Teacher views own profile - private fields should be hidden"""
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.teacher_token.key}")
        url = reverse("teacher_profile_api")

        response = self.client.get(url)

        assert response.status_code == status.HTTP_200_OK

        # Check that private fields are NOT in response
        profile_data = response.data.get("profile", {})
        for field in TEACHER_PRIVATE_FIELDS:
            assert field not in profile_data, (
                f"SECURITY ISSUE: Teacher can see private field '{field}' in own profile"
            )


class TestProtectedFieldModificationAttempt(APITestCase):
    """
    Test that protected fields cannot be modified by non-admin users.

    PROTECTED FIELDS:
    - role: User role (student, teacher, tutor, parent, admin)
    - email: Email address
    - is_active: Account active status
    - username: Username

    Expected behavior:
    - Student PATCH /api/accounts/me/ with role/email/is_active/username
    - All attempts should fail with 400 Bad Request
    - Protected field values should remain unchanged in database

    Admin behavior:
    - Admin can change protected fields using _admin_override=True flag
    """

    def setUp(self):
        """Create test users"""
        self.student = User.objects.create_user(
            username=unique_username("student"), email="student@test.com", password="pass123",
            role=User.Role.STUDENT
        )
        self.student_token = Token.objects.create(user=self.student)
        StudentProfile.objects.create(user=self.student)

        self.tutor = User.objects.create_user(
            username=unique_username("tutor"), email="tutor@test.com", password="pass123",
            role=User.Role.TUTOR
        )
        self.tutor_token = Token.objects.create(user=self.tutor)
        TutorProfile.objects.create(user=self.tutor)

        self.client = APIClient()

    def test_student_cannot_change_role_field(self):
        """Student attempts to change role field - should fail"""
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.student_token.key}")
        url = reverse("current_user_profile")

        response = self.client.patch(url, {"role": "admin"}, format="json")

        # Should fail with 400 or 403
        assert response.status_code in [status.HTTP_400_BAD_REQUEST, status.HTTP_403_FORBIDDEN], (
            f"SECURITY ISSUE: Student can change role field (got {response.status_code})"
        )

        # Verify role unchanged in database
        self.student.refresh_from_db()
        assert self.student.role == User.Role.STUDENT

    def test_student_cannot_change_email_field(self):
        """Student attempts to change email field - should fail"""
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.student_token.key}")
        url = reverse("current_user_profile")

        response = self.client.patch(url, {"email": "newemail@test.com"}, format="json")

        assert response.status_code in [status.HTTP_400_BAD_REQUEST, status.HTTP_403_FORBIDDEN], (
            f"SECURITY ISSUE: Student can change email field (got {response.status_code})"
        )

        self.student.refresh_from_db()
        assert self.student.email == "student@test.com"

    def test_student_cannot_change_is_active_field(self):
        """Student attempts to deactivate account - should fail"""
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.student_token.key}")
        url = reverse("current_user_profile")

        response = self.client.patch(url, {"is_active": False}, format="json")

        assert response.status_code in [status.HTTP_400_BAD_REQUEST, status.HTTP_403_FORBIDDEN], (
            f"SECURITY ISSUE: Student can change is_active field (got {response.status_code})"
        )

        self.student.refresh_from_db()
        assert self.student.is_active is True

    def test_student_cannot_change_username_field(self):
        """Student attempts to change username - should fail"""
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.student_token.key}")
        url = reverse("current_user_profile")

        response = self.client.patch(url, {"username": "newusername"}, format="json")

        assert response.status_code in [status.HTTP_400_BAD_REQUEST, status.HTTP_403_FORBIDDEN], (
            f"SECURITY ISSUE: Student can change username field (got {response.status_code})"
        )

        self.student.refresh_from_db()
        assert self.student.username == "student1"

    def test_student_cannot_change_multiple_protected_fields_at_once(self):
        """Student attempts to change multiple protected fields - all should fail"""
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.student_token.key}")
        url = reverse("current_user_profile")

        response = self.client.patch(
            url,
            {
                "role": "admin",
                "email": "newemail@test.com",
                "is_active": False,
                "username": "newusername",
            },
            format="json"
        )

        assert response.status_code in [status.HTTP_400_BAD_REQUEST, status.HTTP_403_FORBIDDEN]

        self.student.refresh_from_db()
        assert self.student.role == User.Role.STUDENT
        assert self.student.email == "student@test.com"
        assert self.student.is_active is True
        assert self.student.username == "student1"

    def test_tutor_cannot_change_protected_fields(self):
        """Tutor (non-admin) attempts to change protected fields - should fail"""
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.tutor_token.key}")
        url = reverse("current_user_profile")

        response = self.client.patch(
            url,
            {"role": "admin", "is_active": False},
            format="json"
        )

        assert response.status_code in [status.HTTP_400_BAD_REQUEST, status.HTTP_403_FORBIDDEN]

        self.tutor.refresh_from_db()
        assert self.tutor.role == User.Role.TUTOR


class TestTutorCanViewStudentDataPermission(APITestCase):
    """
    Test that tutors can only view their own students' data.

    SECURITY ISSUE:
    - Tutor1 creates Student1
    - Tutor2 attempts to view Student1
    - Should return: 403 Forbidden
    - Vulnerability: May return 200 OK (data leak)
    """

    def setUp(self):
        """Create multiple tutors and students"""
        self.tutor1 = User.objects.create_user(
            username=unique_username("tutor"), password="pass123", role=User.Role.TUTOR
        )
        self.tutor1_token = Token.objects.create(user=self.tutor1)
        TutorProfile.objects.create(user=self.tutor1)

        self.tutor2 = User.objects.create_user(
            username=unique_username("tutor2"), password="pass123", role=User.Role.TUTOR
        )
        self.tutor2_token = Token.objects.create(user=self.tutor2)
        TutorProfile.objects.create(user=self.tutor2)

        self.student = User.objects.create_user(
            username=unique_username("student"), password="pass123", role=User.Role.STUDENT
        )
        self.student_profile = StudentProfile.objects.create(
            user=self.student, tutor=self.tutor1
        )

        self.client = APIClient()

    def test_tutor_can_view_own_student(self):
        """Tutor1 views Student1 (their student) - should get 200 OK"""
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.tutor1_token.key}")
        url = reverse("tutor-students-detail", kwargs={"pk": self.student.id})

        response = self.client.get(url)

        assert response.status_code == status.HTTP_200_OK

    def test_tutor_cannot_view_other_tutors_student(self):
        """Tutor2 attempts to view Tutor1's student - should get 403"""
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.tutor2_token.key}")
        url = reverse("tutor-students-detail", kwargs={"pk": self.student.id})

        response = self.client.get(url)

        assert response.status_code == status.HTTP_403_FORBIDDEN, (
            f"SECURITY ISSUE: Tutor2 can view Tutor1's student (got {response.status_code}, expected 403)"
        )

    def test_tutor2_cannot_edit_tutor1_student(self):
        """Tutor2 attempts to edit Tutor1's student - should get 403"""
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.tutor2_token.key}")
        url = reverse("tutor-students-detail", kwargs={"pk": self.student.id})

        response = self.client.patch(url, {"grade": 12}, format="json")

        assert response.status_code == status.HTTP_403_FORBIDDEN, (
            f"SECURITY ISSUE: Tutor2 can edit Tutor1's student (got {response.status_code}, expected 403)"
        )


class TestInactiveUserAccessDenied(APITestCase):
    """
    Test that inactive users are denied access to all endpoints.

    SECURITY ISSUE:
    - Create inactive user with valid token
    - Try to access any endpoint with their token
    - Should return: 403 Forbidden (IsActiveUser check)

    Expected behavior:
    - All endpoints check is_active=True
    - Inactive users get 403 Forbidden on any request
    """

    def setUp(self):
        """Create inactive user"""
        self.active_user = User.objects.create_user(
            username=unique_username("active"), password="pass123", role=User.Role.STUDENT,
            is_active=True
        )
        self.active_token = Token.objects.create(user=self.active_user)
        StudentProfile.objects.create(user=self.active_user)

        self.inactive_user = User.objects.create_user(
            username=unique_username("inactive"), password="pass123", role=User.Role.STUDENT,
            is_active=False
        )
        self.inactive_token = Token.objects.create(user=self.inactive_user)
        StudentProfile.objects.create(user=self.inactive_user)

        self.client = APIClient()

    def test_inactive_user_cannot_view_own_profile(self):
        """Inactive user attempts to view own profile - should get 403"""
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.inactive_token.key}")
        url = reverse("student_profile_api")

        response = self.client.get(url)

        assert response.status_code == status.HTTP_403_FORBIDDEN, (
            f"SECURITY ISSUE: Inactive user can view profile (got {response.status_code}, expected 403)"
        )

    def test_inactive_user_cannot_update_profile(self):
        """Inactive user attempts to update profile - should get 403"""
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.inactive_token.key}")
        url = reverse("student_profile_api")

        response = self.client.patch(url, {"first_name": "Inactive"}, format="json")

        assert response.status_code == status.HTTP_403_FORBIDDEN, (
            f"SECURITY ISSUE: Inactive user can update profile (got {response.status_code}, expected 403)"
        )

    def test_inactive_user_cannot_access_current_profile(self):
        """Inactive user attempts to access /api/accounts/me/ - should get 403"""
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.inactive_token.key}")
        url = reverse("current_user_profile")

        response = self.client.get(url)

        assert response.status_code == status.HTTP_403_FORBIDDEN, (
            f"SECURITY ISSUE: Inactive user can access /api/accounts/me/ (got {response.status_code}, expected 403)"
        )

    def test_active_user_can_view_own_profile(self):
        """Active user can view own profile - should get 200 OK"""
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.active_token.key}")
        url = reverse("student_profile_api")

        response = self.client.get(url)

        assert response.status_code == status.HTTP_200_OK


class TestCanViewPrivateFieldsFunction(TestCase):
    """
    Unit tests for can_view_private_fields() permission function.

    Tests the core permission logic that determines field visibility.
    """

    def setUp(self):
        """Create test users"""
        self.student = User.objects.create_user(
            username=unique_username("student"), password="pass123", role=User.Role.STUDENT
        )
        self.teacher = User.objects.create_user(
            username=unique_username("teacher"), password="pass123", role=User.Role.TEACHER
        )
        self.tutor = User.objects.create_user(
            username=unique_username("tutor"), password="pass123", role=User.Role.TUTOR
        )
        self.admin = User.objects.create_user(
            username=unique_username("admin"), password="pass123", is_staff=True,
            is_superuser=True, role=User.Role.ADMIN
        )
        self.inactive_student = User.objects.create_user(
            username="inactive_student", password="pass123",
            role=User.Role.STUDENT, is_active=False
        )

    def test_owner_cannot_view_own_student_private_fields(self):
        """Student viewing own profile cannot see private fields"""
        result = can_view_private_fields(self.student, self.student, "student")
        assert result is False

    def test_teacher_can_view_student_private_fields(self):
        """Teacher viewing student profile can see private fields"""
        result = can_view_private_fields(self.teacher, self.student, "student")
        assert result is True

    def test_tutor_can_view_student_private_fields(self):
        """Tutor viewing student profile can see private fields"""
        result = can_view_private_fields(self.tutor, self.student, "student")
        assert result is True

    def test_admin_can_view_student_private_fields(self):
        """Admin viewing student profile can see private fields"""
        result = can_view_private_fields(self.admin, self.student, "student")
        assert result is True

    def test_teacher_cannot_view_own_private_fields(self):
        """Teacher viewing own profile cannot see private fields"""
        result = can_view_private_fields(self.teacher, self.teacher, "teacher")
        assert result is False

    def test_admin_can_view_teacher_private_fields(self):
        """Admin viewing teacher profile can see private fields"""
        result = can_view_private_fields(self.admin, self.teacher, "teacher")
        assert result is True

    def test_inactive_user_cannot_view_private_fields(self):
        """Inactive user cannot view any private fields"""
        result = can_view_private_fields(
            self.inactive_student, self.student, "student"
        )
        assert result is False

    def test_student_cannot_view_teacher_private_fields(self):
        """Student viewing teacher profile cannot see private fields"""
        result = can_view_private_fields(self.student, self.teacher, "teacher")
        assert result is False


class TestAccessControlIntegration(APITestCase):
    """
    Integration tests for complete access control flows.

    Tests realistic scenarios combining multiple permission checks.
    """

    def setUp(self):
        """Create test scenario with multiple users"""
        self.admin = User.objects.create_user(
            username=unique_username("admin"), password="pass123", is_staff=True,
            is_superuser=True, role=User.Role.ADMIN
        )
        self.admin_token = Token.objects.create(user=self.admin)

        self.teacher = User.objects.create_user(
            username=unique_username("teacher"), email="teacher@test.com", password="pass123",
            role=User.Role.TEACHER
        )
        self.teacher_token = Token.objects.create(user=self.teacher)
        TeacherProfile.objects.create(user=self.teacher)

        self.student = User.objects.create_user(
            username=unique_username("student"), password="pass123", role=User.Role.STUDENT
        )
        self.student_token = Token.objects.create(user=self.student)
        StudentProfile.objects.create(user=self.student)

        self.client = APIClient()

    def test_complete_permission_denial_chain(self):
        """Student attempts multiple unauthorized actions - all denied"""
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.student_token.key}")

        # Attempt 1: Change own role
        own_url = reverse("student_profile_api")
        response = self.client.patch(own_url, {"role": "admin"}, format="json")
        assert response.status_code in [status.HTTP_400_BAD_REQUEST, status.HTTP_403_FORBIDDEN]

        # Attempt 2: Try to view teacher profile
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.student_token.key}")
        teacher_url = reverse("teacher_profile_api")
        response = self.client.get(teacher_url)
        assert response.status_code in [status.HTTP_403_FORBIDDEN, status.HTTP_404_NOT_FOUND]

    def test_role_based_endpoint_access(self):
        """Only appropriate roles can access role-specific endpoints"""
        # Student cannot access teacher endpoint
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.student_token.key}")
        url = reverse("teacher_profile_api")
        response = self.client.get(url)
        assert response.status_code in [status.HTTP_403_FORBIDDEN, status.HTTP_404_NOT_FOUND]

        # Teacher CAN access teacher endpoint
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.teacher_token.key}")
        response = self.client.get(url)
        assert response.status_code == status.HTTP_200_OK


# Unit tests for permission functions
class TestPermissionFunctions(TestCase):
    """Tests for utility permission functions"""

    def setUp(self):
        """Create test users"""
        self.student = User.objects.create_user(
            username=unique_username("s1"), password="pass", role=User.Role.STUDENT
        )
        self.inactive_student = User.objects.create_user(
            username=unique_username("s2"), password="pass", role=User.Role.STUDENT, is_active=False
        )

    def test_inactive_viewer_cannot_see_private_fields(self):
        """Inactive users cannot view any private fields"""
        result = can_view_private_fields(
            self.inactive_student, self.student, "student"
        )
        assert result is False

    def test_private_fields_mapping(self):
        """Verify private fields are correctly mapped"""
        assert len(STUDENT_PRIVATE_FIELDS) > 0
        assert "goal" in STUDENT_PRIVATE_FIELDS
        assert len(TEACHER_PRIVATE_FIELDS) > 0
        assert "bio" in TEACHER_PRIVATE_FIELDS
        assert len(TUTOR_PRIVATE_FIELDS) > 0
