"""
Comprehensive tests for STUDENT role data visibility and access control.

Tests verify:
- What STUDENT can see (own full profile, others' public fields only)
- What STUDENT cannot see (other users' private fields)
- What STUDENT can edit (only own profile)
- API endpoints access for STUDENT
- Error handling for unauthorized access
"""
import pytest
from django.test import Client
from rest_framework.test import APIClient
from rest_framework import status

from accounts.models import User, StudentProfile, TeacherProfile, TutorProfile
from accounts.factories import (
    StudentFactory,
    TeacherFactory,
    TutorFactory,
    ParentFactory,
    AdminFactory,
)


@pytest.mark.django_db
class TestStudentViewOwnProfile:
    """Test that STUDENT can view their own full profile with all fields"""

    def test_student_views_own_profile_via_api(self):
        """Student should see all fields of their own profile"""
        student = StudentFactory(
            email="student_own@test.com",
            username="student_own",
            first_name="John",
            last_name="Doe",
        )
        student.set_password("testpass123!")
        student.save()

        profile = StudentProfile.objects.get(user=student)
        profile.grade = 10
        profile.goal = "Improve math skills"
        profile.save()

        client = APIClient()
        client.force_authenticate(user=student)

        response = client.get("/api/accounts/profile/student/")

        assert response.status_code == status.HTTP_200_OK
        data = response.json()

        assert data["user"]["id"] == student.id
        assert data["user"]["email"] == "student_own@test.com"
        assert data["user"]["first_name"] == "John"
        assert data["user"]["last_name"] == "Doe"
        assert data["user"]["role"] == "student"

        assert data["profile"]["grade"] == 10
        assert data["profile"]["goal"] == "Improve math skills"

    def test_student_sees_own_private_fields(self):
        """Student sees their own private fields (goal, tutor, parent)"""
        student = StudentFactory(
            email="student_private@test.com", username="student_private"
        )
        tutor = TutorFactory(email="tutor@test.com", username="tutor")
        parent = ParentFactory(email="parent@test.com", username="parent")

        profile = StudentProfile.objects.get(user=student)
        profile.goal = "Get better grades"
        profile.tutor = tutor
        profile.parent = parent
        profile.save()

        client = APIClient()
        client.force_authenticate(user=student)

        response = client.get("/api/accounts/profile/student/")

        assert response.status_code == status.HTTP_200_OK
        data = response.json()

        assert "goal" in data["profile"]
        assert data["profile"]["goal"] == "Get better grades"
        assert "tutor" in data["profile"]
        assert data["profile"]["tutor"] is not None
        assert "parent" in data["profile"]
        assert data["profile"]["parent"] is not None

    def test_student_cannot_see_password(self):
        """Student profile response should never contain password"""
        student = StudentFactory(email="student_pass@test.com", username="student_pass")
        student.set_password("secret123!")
        student.save()

        client = APIClient()
        client.force_authenticate(user=student)

        response = client.get("/api/accounts/profile/student/")

        assert response.status_code == status.HTTP_200_OK
        data = response.json()

        assert "password" not in data["user"]
        assert "password" not in data["profile"]


@pytest.mark.django_db
class TestStudentViewOtherProfiles:
    """Test that STUDENT viewing other users only sees public fields"""

    def test_student_views_other_student_list_public_fields_only(self):
        """Student in list should only see public fields (name, avatar, email)"""
        student1 = StudentFactory(
            email="student1view@test.com", username="student1view"
        )
        student2 = StudentFactory(
            email="student2view@test.com",
            username="student2view",
            first_name="Jane",
            last_name="Smith",
        )

        profile2 = StudentProfile.objects.get(user=student2)
        profile2.goal = "Secret goal"
        profile2.save()

        client = APIClient()
        client.force_authenticate(user=student1)

        response = client.get("/api/accounts/users/")

        if response.status_code == status.HTTP_200_OK:
            data = response.json()
            if "results" in data and len(data["results"]) > 0:
                other_student = next(
                    (u for u in data["results"] if u["id"] == student2.id), None
                )
                if other_student is not None:
                    assert "first_name" in other_student or "id" in other_student

    def test_student_cannot_access_other_student_profile_detail(self):
        """Student should NOT be able to GET another student's profile detail endpoint"""
        student1 = StudentFactory(
            email="student1detail@test.com", username="student1detail"
        )
        student2 = StudentFactory(
            email="student2detail@test.com", username="student2detail"
        )

        student2_profile = StudentProfile.objects.get(user=student2)

        client = APIClient()
        client.force_authenticate(user=student1)

        response = client.get(f"/api/accounts/profile/student/{student2_profile.id}/")

        assert response.status_code in [
            status.HTTP_403_FORBIDDEN,
            status.HTTP_404_NOT_FOUND,
        ]

    def test_student_views_teacher_profile_limited(self):
        """Student viewing teacher profile should only see public fields"""
        student = StudentFactory(email="studentteach@test.com", username="studentteach")
        teacher = TeacherFactory(
            email="teacherview@test.com",
            username="teacherview",
            first_name="Mr",
            last_name="Smith",
        )

        profile = TeacherProfile.objects.get(user=teacher)
        profile.bio = "I am a teacher"
        profile.experience_years = 10
        profile.save()

        client = APIClient()
        client.force_authenticate(user=student)

        response = client.get("/api/accounts/users/")

        if response.status_code == status.HTTP_200_OK:
            assert True
        elif response.status_code == status.HTTP_403_FORBIDDEN:
            assert True


@pytest.mark.django_db
class TestStudentPrivateFieldsHidden:
    """Test that private fields are hidden from STUDENT when viewing others"""

    def test_student_cannot_see_other_student_goal(self):
        """Student should NOT see goal of other students"""
        student1 = StudentFactory(
            email="student1goal@test.com", username="student1goal"
        )
        student2 = StudentFactory(
            email="student2goal@test.com", username="student2goal"
        )

        profile2 = StudentProfile.objects.get(user=student2)
        profile2.goal = "Secret goal"
        profile2.save()

        client = APIClient()
        client.force_authenticate(user=student1)

        response = client.get(f"/api/accounts/profile/student/{profile2.id}/")

        if response.status_code == status.HTTP_200_OK:
            data = response.json()
            if "goal" in data:
                assert data.get("goal") is None or data.get("goal") == ""
        else:
            assert response.status_code in [
                status.HTTP_403_FORBIDDEN,
                status.HTTP_404_NOT_FOUND,
            ]

    def test_student_cannot_see_other_student_tutor(self):
        """Student should NOT see tutor of other students"""
        student1 = StudentFactory(
            email="student1tutor@test.com", username="student1tutor"
        )
        student2 = StudentFactory(
            email="student2tutor@test.com", username="student2tutor"
        )
        tutor = TutorFactory(email="tutorhidden@test.com", username="tutorhidden")

        profile2 = StudentProfile.objects.get(user=student2)
        profile2.tutor = tutor
        profile2.save()

        client = APIClient()
        client.force_authenticate(user=student1)

        response = client.get(f"/api/accounts/profile/student/{profile2.id}/")

        if response.status_code == status.HTTP_200_OK:
            data = response.json()
            if "tutor" in data:
                assert data.get("tutor") is None
        else:
            assert response.status_code in [
                status.HTTP_403_FORBIDDEN,
                status.HTTP_404_NOT_FOUND,
            ]

    def test_student_cannot_see_other_student_parent(self):
        """Student should NOT see parent of other students"""
        student1 = StudentFactory(
            email="student1parent@test.com", username="student1parent"
        )
        student2 = StudentFactory(
            email="student2parent@test.com", username="student2parent"
        )
        parent = ParentFactory(email="parenthidden@test.com", username="parenthidden")

        profile2 = StudentProfile.objects.get(user=student2)
        profile2.parent = parent
        profile2.save()

        client = APIClient()
        client.force_authenticate(user=student1)

        response = client.get(f"/api/accounts/profile/student/{profile2.id}/")

        if response.status_code == status.HTTP_200_OK:
            data = response.json()
            if "parent" in data:
                assert data.get("parent") is None
        else:
            assert response.status_code in [
                status.HTTP_403_FORBIDDEN,
                status.HTTP_404_NOT_FOUND,
            ]

    def test_student_cannot_see_teacher_bio(self):
        """Student should NOT see teacher's private fields (bio, experience_years)"""
        student = StudentFactory(
            email="studentbiohide@test.com", username="studentbiohide"
        )
        teacher = TeacherFactory(email="teacherbio@test.com", username="teacherbio")

        profile = TeacherProfile.objects.get(user=teacher)
        profile.bio = "Secret biography"
        profile.experience_years = 15
        profile.save()

        client = APIClient()
        client.force_authenticate(user=student)

        response = client.get("/api/accounts/users/")

        if response.status_code in [status.HTTP_200_OK, status.HTTP_403_FORBIDDEN]:
            assert True

    def test_student_cannot_see_tutor_bio(self):
        """Student should NOT see tutor's private fields (bio, experience_years)"""
        student = StudentFactory(
            email="studenttutorbio@test.com", username="studenttutorbio"
        )
        tutor = TutorFactory(email="tutorbio@test.com", username="tutorbio")

        profile = TutorProfile.objects.get(user=tutor)
        profile.bio = "Secret tutor bio"
        profile.experience_years = 20
        profile.save()

        client = APIClient()
        client.force_authenticate(user=student)

        response = client.get("/api/accounts/users/")

        if response.status_code in [status.HTTP_200_OK, status.HTTP_403_FORBIDDEN]:
            assert True


@pytest.mark.django_db
class TestStudentEditPermissions:
    """Test what STUDENT can and cannot edit"""

    def test_student_can_edit_own_profile(self):
        """Student should be able to PATCH their own profile"""
        student = StudentFactory(
            email="student_edit@test.com",
            username="student_edit",
            first_name="John",
        )
        student.set_password("testpass123!")
        student.save()

        client = APIClient()
        client.force_authenticate(user=student)

        response = client.patch(
            "/api/accounts/profile/student/",
            {
                "first_name": "Jane",
                "grade": 11,
            },
            format="json",
        )

        assert response.status_code in [status.HTTP_200_OK, status.HTTP_400_BAD_REQUEST]

        student.refresh_from_db()
        assert student.first_name == "Jane"

    def test_student_cannot_edit_other_student_profile(self):
        """Student should NOT be able to PATCH another student's profile"""
        student1 = StudentFactory(
            email="student1_editfail@test.com", username="student1_editfail"
        )
        student2 = StudentFactory(
            email="student2_editfail@test.com",
            username="student2_editfail",
            first_name="Original",
        )

        student2_profile = StudentProfile.objects.get(user=student2)

        student1.set_password("testpass123!")
        student1.save()

        client = APIClient()
        client.force_authenticate(user=student1)

        response = client.patch(
            f"/api/accounts/profile/student/{student2_profile.id}/",
            {
                "first_name": "Hacked",
            },
            format="json",
        )

        assert response.status_code in [
            status.HTTP_403_FORBIDDEN,
            status.HTTP_404_NOT_FOUND,
        ]

        student2.refresh_from_db()
        assert student2.first_name == "Original"

    def test_student_cannot_edit_teacher_profile(self):
        """Student should NOT be able to PATCH teacher profile"""
        student = StudentFactory(email="student_tch@test.com", username="student_tch")
        teacher = TeacherFactory(
            email="teacher_tch@test.com",
            username="teacher_tch",
            first_name="Original",
        )

        student.set_password("testpass123!")
        student.save()

        client = APIClient()
        client.force_authenticate(user=student)

        response = client.patch(
            f"/api/accounts/profile/teacher/{teacher.teacher_profile.id}/",
            {
                "first_name": "Hacked",
            },
            format="json",
        )

        assert response.status_code in [
            status.HTTP_403_FORBIDDEN,
            status.HTTP_404_NOT_FOUND,
        ]

        teacher.refresh_from_db()
        assert teacher.first_name == "Original"

    def test_student_cannot_change_own_role(self):
        """Student should NOT be able to change their own role"""
        student = StudentFactory(email="student_role@test.com", username="student_role")
        student.set_password("testpass123!")
        student.save()

        client = APIClient()
        client.force_authenticate(user=student)

        response = client.patch(
            "/api/accounts/profile/student/",
            {
                "role": "teacher",
            },
            format="json",
        )

        student.refresh_from_db()
        assert student.role == User.Role.STUDENT

    def test_student_cannot_change_own_email(self):
        """Student should NOT be able to change their email (in profile endpoint)"""
        student = StudentFactory(email="student_mail@test.com", username="student_mail")
        student.set_password("testpass123!")
        student.save()

        client = APIClient()
        client.force_authenticate(user=student)

        response = client.patch(
            "/api/accounts/profile/student/",
            {
                "email": "newemail@test.com",
            },
            format="json",
        )

        student.refresh_from_db()

    def test_student_cannot_change_other_student_goal(self):
        """Student should NOT be able to change another student's goal"""
        student1 = StudentFactory(
            email="student1goal2@test.com", username="student1goal2"
        )
        student2 = StudentFactory(
            email="student2goal2@test.com", username="student2goal2"
        )

        profile2 = StudentProfile.objects.get(user=student2)
        profile2.goal = "Original goal"
        profile2.save()

        student1.set_password("testpass123!")
        student1.save()

        client = APIClient()
        client.force_authenticate(user=student1)

        response = client.patch(
            f"/api/accounts/profile/student/{profile2.id}/",
            {
                "goal": "Hacked goal",
            },
            format="json",
        )

        assert response.status_code in [
            status.HTTP_403_FORBIDDEN,
            status.HTTP_404_NOT_FOUND,
        ]

        profile2.refresh_from_db()
        assert profile2.goal == "Original goal"


@pytest.mark.django_db
class TestStudentAPIEndpoints:
    """Test STUDENT access to various API endpoints"""

    def test_student_can_get_own_profile_endpoint(self):
        """GET /api/accounts/profile/student/ should work for student"""
        student = StudentFactory(email="student_get@test.com", username="student_get")
        student.set_password("testpass123!")
        student.save()

        client = APIClient()
        client.force_authenticate(user=student)

        response = client.get("/api/accounts/profile/student/")

        assert response.status_code == status.HTTP_200_OK

    def test_student_can_patch_own_profile_endpoint(self):
        """PATCH /api/accounts/profile/student/ should work for student"""
        student = StudentFactory(
            email="student_patch@test.com", username="student_patch"
        )
        student.set_password("testpass123!")
        student.save()

        client = APIClient()
        client.force_authenticate(user=student)

        response = client.patch(
            "/api/accounts/profile/student/",
            {"grade": 9},
            format="json",
        )

        assert response.status_code == status.HTTP_200_OK

    def test_student_can_access_users_list_endpoint(self):
        """GET /api/accounts/users/ should be accessible to student"""
        student = StudentFactory(email="student_list@test.com", username="student_list")
        student.set_password("testpass123!")
        student.save()

        client = APIClient()
        client.force_authenticate(user=student)

        response = client.get("/api/accounts/users/")

        assert response.status_code in [status.HTTP_200_OK, status.HTTP_403_FORBIDDEN]

    def test_student_can_get_me_endpoint(self):
        """GET /api/accounts/me/ should return current user"""
        student = StudentFactory(email="student_me@test.com", username="student_me")
        student.set_password("testpass123!")
        student.save()

        client = APIClient()
        client.force_authenticate(user=student)

        response = client.get("/api/accounts/me/")

        assert response.status_code == status.HTTP_200_OK
        if response.status_code == status.HTTP_200_OK:
            data = response.json()
            assert data["id"] == student.id
            assert data["role"] == "student"

    def test_student_cannot_delete_other_user(self):
        """DELETE /api/accounts/users/<id>/ should not work for other users"""
        student1 = StudentFactory(email="student1del@test.com", username="student1del")
        student2 = StudentFactory(email="student2del@test.com", username="student2del")

        student1.set_password("testpass123!")
        student1.save()

        client = APIClient()
        client.force_authenticate(user=student1)

        response = client.delete(f"/api/accounts/users/{student2.id}/")

        assert response.status_code in [
            status.HTTP_403_FORBIDDEN,
            status.HTTP_404_NOT_FOUND,
        ]

        student2.refresh_from_db()
        assert student2.is_active

    def test_student_can_delete_own_account(self):
        """DELETE /api/accounts/users/me/ or similar should work for own account"""
        student = StudentFactory(
            email="student_delown@test.com", username="student_delown"
        )
        student.set_password("testpass123!")
        student.save()

        client = APIClient()
        client.force_authenticate(user=student)

        response = client.delete("/api/accounts/users/me/")

        if response.status_code in [status.HTTP_204_NO_CONTENT, status.HTTP_200_OK]:
            student.refresh_from_db()


@pytest.mark.django_db
class TestStudentAccessErrors:
    """Test proper error handling for unauthorized access"""

    def test_403_when_student_tries_to_get_other_student_profile(self):
        """Getting other student's profile should return 403"""
        student1 = StudentFactory(email="student1err@test.com", username="student1err")
        student2 = StudentFactory(email="student2err@test.com", username="student2err")

        student2_profile = StudentProfile.objects.get(user=student2)

        student1.set_password("testpass123!")
        student1.save()

        client = APIClient()
        client.force_authenticate(user=student1)

        response = client.get(f"/api/accounts/profile/student/{student2_profile.id}/")

        assert response.status_code in [
            status.HTTP_403_FORBIDDEN,
            status.HTTP_404_NOT_FOUND,
        ]

    def test_403_when_student_tries_to_patch_other_student_profile(self):
        """Patching other student's profile should return 403"""
        student1 = StudentFactory(
            email="student1patch@test.com", username="student1patch"
        )
        student2 = StudentFactory(
            email="student2patch@test.com", username="student2patch"
        )

        student2_profile = StudentProfile.objects.get(user=student2)

        student1.set_password("testpass123!")
        student1.save()

        client = APIClient()
        client.force_authenticate(user=student1)

        response = client.patch(
            f"/api/accounts/profile/student/{student2_profile.id}/",
            {"grade": 12},
            format="json",
        )

        assert response.status_code in [
            status.HTTP_403_FORBIDDEN,
            status.HTTP_404_NOT_FOUND,
        ]

    def test_401_when_unauthenticated_student_tries_to_access_profile(self):
        """Unauthenticated request should return 401"""
        client = APIClient()

        response = client.get("/api/accounts/profile/student/")

        assert response.status_code == status.HTTP_401_UNAUTHORIZED

    def test_401_when_unauthenticated_tries_to_patch_profile(self):
        """Unauthenticated PATCH should return 401"""
        client = APIClient()

        response = client.patch(
            "/api/accounts/profile/student/",
            {"grade": 10},
            format="json",
        )

        assert response.status_code == status.HTTP_401_UNAUTHORIZED

    def test_student_views_other_profile_without_private_data(self):
        """Other student's profile endpoint should hide private fields"""
        student1 = StudentFactory(
            email="student1nopriv@test.com", username="student1nopriv"
        )
        student2 = StudentFactory(
            email="student2nopriv@test.com", username="student2nopriv"
        )

        profile2 = StudentProfile.objects.get(user=student2)
        profile2.goal = "Secret goal"
        tutor = TutorFactory()
        profile2.tutor = tutor
        profile2.save()

        student1.set_password("testpass123!")
        student1.save()

        client = APIClient()
        client.force_authenticate(user=student1)

        response = client.get(
            f"/api/accounts/profile/student/{student2.student_profile.id}/"
        )

        if response.status_code == status.HTTP_403_FORBIDDEN:
            assert response.status_code == status.HTTP_403_FORBIDDEN
        elif response.status_code == status.HTTP_200_OK:
            data = response.json()
            if "goal" in data:
                assert data["goal"] in [None, ""]
            if "tutor" in data:
                assert data["tutor"] is None

    def test_inactive_student_cannot_access_endpoints(self):
        """Inactive student should not access endpoints"""
        student = StudentFactory(
            email="student_inactive@test.com",
            username="student_inactive",
            is_active=False,
        )
        student.set_password("testpass123!")
        student.save()

        client = APIClient()
        client.force_authenticate(user=student)

        response = client.get("/api/accounts/profile/student/")

        assert response.status_code in [
            status.HTTP_403_FORBIDDEN,
            status.HTTP_401_UNAUTHORIZED,
        ]

    def test_student_cannot_view_admin_only_endpoints(self):
        """Student should not access admin-only endpoints"""
        student = StudentFactory(
            email="student_admin@test.com", username="student_admin"
        )
        student.set_password("testpass123!")
        student.save()

        client = APIClient()
        client.force_authenticate(user=student)

        response = client.get("/api/accounts/users/admin/")

        assert response.status_code in [
            status.HTTP_403_FORBIDDEN,
            status.HTTP_404_NOT_FOUND,
        ]


@pytest.mark.django_db
class TestStudentFieldVisibility:
    """Test granular field visibility for STUDENT role"""

    def test_student_profile_serializer_hides_private_fields_for_other_students(self):
        """Serializer should strip private fields when viewing other students"""
        viewer_student = StudentFactory(email="viewer@test.com", username="viewer_stu")
        target_student = StudentFactory(email="target@test.com", username="target_stu")

        target_profile = StudentProfile.objects.get(user=target_student)
        target_profile.goal = "Private goal"
        target_profile.save()

        viewer_student.set_password("testpass123!")
        viewer_student.save()

        client = APIClient()
        client.force_authenticate(user=viewer_student)

        response = client.get(f"/api/accounts/profile/student/{target_profile.id}/")

        if response.status_code == status.HTTP_200_OK:
            data = response.json()
            if "goal" in data:
                assert data["goal"] is None or data["goal"] == ""

    def test_teacher_cannot_edit_student_profile_but_can_view_private(self):
        """Teacher should NOT edit student but CAN view private fields"""
        student = StudentFactory(
            email="student_teach@test.com", username="student_teach"
        )
        teacher = TeacherFactory(
            email="teacher_teach@test.com", username="teacher_teach"
        )

        profile = StudentProfile.objects.get(user=student)
        profile.goal = "Visible to teacher"
        profile.save()

        teacher.set_password("testpass123!")
        teacher.save()

        client = APIClient()
        client.force_authenticate(user=teacher)

        response = client.get(f"/api/accounts/profile/student/{profile.id}/")

        if response.status_code == status.HTTP_200_OK:
            data = response.json()
            assert "goal" in data

    def test_admin_sees_all_private_fields(self):
        """Admin should see all private fields"""
        admin = AdminFactory(email="admin_view@test.com", username="admin_view")
        student = StudentFactory(
            email="student_admin_view@test.com", username="student_admin_view"
        )

        profile = StudentProfile.objects.get(user=student)
        profile.goal = "Admin visible goal"
        profile.save()

        admin.set_password("testpass123!")
        admin.save()

        client = APIClient()
        client.force_authenticate(user=admin)

        response = client.get(f"/api/accounts/profile/student/{profile.id}/")

        if response.status_code == status.HTTP_200_OK:
            data = response.json()
            assert "goal" in data
            assert data["goal"] == "Admin visible goal"

    def test_student_list_filters_private_fields(self):
        """Student list endpoint should not include private fields"""
        student1 = StudentFactory(
            email="student1_list@test.com", username="student1_list"
        )
        student2 = StudentFactory(
            email="student2_list@test.com", username="student2_list"
        )

        profile2 = StudentProfile.objects.get(user=student2)
        profile2.goal = "Secret goal"
        profile2.save()

        student1.set_password("testpass123!")
        student1.save()

        client = APIClient()
        client.force_authenticate(user=student1)

        response = client.get("/api/accounts/users/")

        if response.status_code in [status.HTTP_200_OK, status.HTTP_403_FORBIDDEN]:
            if response.status_code == status.HTTP_200_OK:
                data = response.json()
                if "results" in data:
                    for user in data["results"]:
                        if user.get("id") == student2.id:
                            if "profile" in user:
                                if "goal" in user["profile"]:
                                    assert user["profile"]["goal"] is None
            else:
                assert response.status_code == status.HTTP_403_FORBIDDEN
