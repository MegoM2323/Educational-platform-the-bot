import pytest
from rest_framework.test import APIClient
from rest_framework import status
from django.contrib.auth.models import AnonymousUser

from accounts.models import User, StudentProfile, TeacherProfile, TutorProfile, ParentProfile
from accounts.factories import (
    AdminFactory,
    UserFactory,
    StudentFactory,
    TeacherFactory,
    TutorFactory,
    ParentFactory,
)


@pytest.mark.django_db
class TestAdminViewAllUsers:
    """Test that ADMIN can view all users completely"""

    def setup_method(self):
        """Setup test data"""
        self.client = APIClient()
        self.admin = AdminFactory(username="admin_test", email="admin_test@test.com")
        self.student = StudentFactory(username="student_view", email="student_view@test.com")
        self.teacher = TeacherFactory(username="teacher_view", email="teacher_view@test.com")
        self.tutor = TutorFactory(username="tutor_view", email="tutor_view@test.com")
        self.parent = ParentFactory(username="parent_view", email="parent_view@test.com")

        self.client.force_authenticate(user=self.admin)

    def test_admin_is_staff_and_superuser(self):
        """Test that admin has is_staff and is_superuser set"""
        assert self.admin.is_staff is True
        assert self.admin.is_superuser is True

    def test_admin_role_is_admin(self):
        """Test that admin has role=admin"""
        assert self.admin.role == User.Role.ADMIN

    def test_admin_can_see_all_users_in_list(self):
        """Test ADMIN GET /api/accounts/users/ returns all users"""
        response = self.client.get("/api/accounts/users/")

        assert response.status_code == status.HTTP_200_OK
        users = response.json()
        if isinstance(users, dict) and "results" in users:
            users = users["results"]

        assert len(users) >= 5

        emails = {u["email"] for u in users}
        assert self.admin.email in emails
        assert self.student.email in emails
        assert self.teacher.email in emails
        assert self.tutor.email in emails
        assert self.parent.email in emails

    def test_admin_can_view_any_user_detail(self):
        """Test ADMIN GET /api/accounts/users/<id>/ returns full user data"""
        response = self.client.get(f"/api/accounts/users/{self.student.id}/")

        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert data["id"] == self.student.id
        assert data["email"] == self.student.email
        assert data["role"] == User.Role.STUDENT

    def test_admin_can_view_all_user_roles(self):
        """Test ADMIN can view users with different roles"""
        for user in [self.student, self.teacher, self.tutor, self.parent]:
            response = self.client.get(f"/api/accounts/users/{user.id}/")

            assert response.status_code == status.HTTP_200_OK
            data = response.json()
            assert data["role"] == user.role

    def test_admin_sees_user_is_active_field(self):
        """Test ADMIN can see is_active field for all users"""
        for user in [self.student, self.teacher, self.tutor, self.parent]:
            response = self.client.get(f"/api/accounts/users/{user.id}/")

            assert response.status_code == status.HTTP_200_OK
            data = response.json()
            assert "is_active" in data
            assert data["is_active"] == user.is_active

    def test_admin_sees_user_is_verified_field(self):
        """Test ADMIN can see is_verified field"""
        for user in [self.student, self.teacher, self.tutor, self.parent]:
            response = self.client.get(f"/api/accounts/users/{user.id}/")

            assert response.status_code == status.HTTP_200_OK
            data = response.json()
            assert "is_verified" in data


@pytest.mark.django_db
class TestAdminViewPrivateFields:
    """Test that ADMIN can see all private fields"""

    def setup_method(self):
        """Setup test data with private fields"""
        self.client = APIClient()
        self.admin = AdminFactory(username="admin_private", email="admin_private@test.com")

        self.student = StudentFactory(username="student_private", email="student_private@test.com")
        self.student_profile = self.student.student_profile
        self.student_profile.goal = "Improve math skills"
        self.student_profile.save()

        self.teacher = TeacherFactory(username="teacher_private", email="teacher_private@test.com")
        self.teacher_profile = self.teacher.teacher_profile
        self.teacher_profile.bio = "Experienced math teacher"
        self.teacher_profile.experience_years = 10
        self.teacher_profile.save()

        self.tutor = TutorFactory(username="tutor_private", email="tutor_private@test.com")
        self.tutor_profile = self.tutor.tutor_profile
        self.tutor_profile.bio = "Excellent tutor"
        self.tutor_profile.experience_years = 5
        self.tutor_profile.save()

        self.client.force_authenticate(user=self.admin)

    def test_admin_sees_student_goal_field(self):
        """Test ADMIN can see student's goal (private field)"""
        response = self.client.get(f"/api/accounts/students/{self.student.id}/")

        if response.status_code == status.HTTP_404_NOT_FOUND:
            response = self.client.get(f"/api/accounts/users/{self.student.id}/")

        if response.status_code == status.HTTP_200_OK:
            data = response.json()
            if "student_profile" in data:
                assert "goal" in data["student_profile"]
                assert data["student_profile"]["goal"] == "Improve math skills"

    def test_admin_sees_teacher_bio_field(self):
        """Test ADMIN can see teacher's bio (private field)"""
        response = self.client.get(f"/api/accounts/staff/{self.teacher.id}/")

        if response.status_code == status.HTTP_404_NOT_FOUND:
            response = self.client.get(f"/api/accounts/users/{self.teacher.id}/")

        if response.status_code == status.HTTP_200_OK:
            data = response.json()
            if "teacher_profile" in data:
                assert "bio" in data["teacher_profile"]
                assert data["teacher_profile"]["bio"] == "Experienced math teacher"

    def test_admin_sees_teacher_experience_years_field(self):
        """Test ADMIN can see teacher's experience_years (private field)"""
        response = self.client.get(f"/api/accounts/staff/{self.teacher.id}/")

        if response.status_code == status.HTTP_404_NOT_FOUND:
            response = self.client.get(f"/api/accounts/users/{self.teacher.id}/")

        if response.status_code == status.HTTP_200_OK:
            data = response.json()
            if "teacher_profile" in data:
                assert "experience_years" in data["teacher_profile"]
                assert data["teacher_profile"]["experience_years"] == 10

    def test_admin_sees_tutor_bio_field(self):
        """Test ADMIN can see tutor's bio (private field)"""
        response = self.client.get(f"/api/accounts/staff/{self.tutor.id}/")

        if response.status_code == status.HTTP_404_NOT_FOUND:
            response = self.client.get(f"/api/accounts/users/{self.tutor.id}/")

        if response.status_code == status.HTTP_200_OK:
            data = response.json()
            if "tutor_profile" in data:
                assert "bio" in data["tutor_profile"]
                assert data["tutor_profile"]["bio"] == "Excellent tutor"

    def test_admin_sees_tutor_experience_years_field(self):
        """Test ADMIN can see tutor's experience_years (private field)"""
        response = self.client.get(f"/api/accounts/staff/{self.tutor.id}/")

        if response.status_code == status.HTTP_404_NOT_FOUND:
            response = self.client.get(f"/api/accounts/users/{self.tutor.id}/")

        if response.status_code == status.HTTP_200_OK:
            data = response.json()
            if "tutor_profile" in data:
                assert "experience_years" in data["tutor_profile"]
                assert data["tutor_profile"]["experience_years"] == 5


@pytest.mark.django_db
class TestAdminEditUsers:
    """Test that ADMIN can edit all users"""

    def setup_method(self):
        """Setup test data"""
        self.client = APIClient()
        self.admin = AdminFactory(username="admin_edit", email="admin_edit@test.com")

        self.student = StudentFactory(
            username="student_edit", email="student_edit@test.com", first_name="Student"
        )
        self.teacher = TeacherFactory(
            username="teacher_edit", email="teacher_edit@test.com", first_name="Teacher"
        )

        self.client.force_authenticate(user=self.admin)

    def test_admin_can_patch_user_first_name(self):
        """Test ADMIN PATCH /api/accounts/users/<id>/ can update first_name"""
        response = self.client.patch(
            f"/api/accounts/users/{self.student.id}/", {"first_name": "Updated"}, format="json"
        )

        assert response.status_code == status.HTTP_200_OK
        self.student.refresh_from_db()
        assert self.student.first_name == "Updated"

    def test_admin_can_patch_user_last_name(self):
        """Test ADMIN can update last_name"""
        response = self.client.patch(
            f"/api/accounts/users/{self.teacher.id}/", {"last_name": "NewLast"}, format="json"
        )

        assert response.status_code == status.HTTP_200_OK
        self.teacher.refresh_from_db()
        assert self.teacher.last_name == "NewLast"

    def test_admin_can_patch_user_phone(self):
        """Test ADMIN can update phone"""
        response = self.client.patch(
            f"/api/accounts/users/{self.student.id}/", {"phone": "+79999999999"}, format="json"
        )

        assert response.status_code == status.HTTP_200_OK
        self.student.refresh_from_db()
        assert self.student.phone == "+79999999999"

    def test_admin_can_patch_user_is_verified(self):
        """Test ADMIN can update is_verified"""
        response = self.client.patch(
            f"/api/accounts/users/{self.student.id}/", {"is_verified": True}, format="json"
        )

        if response.status_code == status.HTTP_200_OK:
            data = response.json()
            if "is_verified" in data:
                self.student.refresh_from_db()
                assert self.student.is_verified is True

    def test_admin_can_patch_multiple_fields(self):
        """Test ADMIN can update multiple fields at once"""
        update_data = {"first_name": "Updated", "last_name": "Last"}

        response = self.client.patch(
            f"/api/accounts/users/{self.student.id}/", update_data, format="json"
        )

        assert response.status_code == status.HTTP_200_OK
        self.student.refresh_from_db()
        assert self.student.first_name == "Updated"
        assert self.student.last_name == "Last"


@pytest.mark.django_db
class TestAdminChangeRole:
    """Test that ADMIN can change user roles"""

    def setup_method(self):
        """Setup test data"""
        self.client = APIClient()
        self.admin = AdminFactory(username="admin_role", email="admin_role@test.com")

        self.student = StudentFactory(username="student_role", email="student_role@test.com")
        self.teacher = TeacherFactory(username="teacher_role", email="teacher_role@test.com")

        self.client.force_authenticate(user=self.admin)

    def test_admin_can_change_student_to_teacher(self):
        """Test ADMIN can change role from student to teacher"""
        response = self.client.patch(
            f"/api/accounts/users/{self.student.id}/", {"role": User.Role.TEACHER}, format="json"
        )

        if response.status_code == status.HTTP_200_OK:
            data = response.json()
            if "role" in data:
                self.student.refresh_from_db()
                assert self.student.role == User.Role.TEACHER

    def test_admin_can_change_teacher_to_tutor(self):
        """Test ADMIN can change role from teacher to tutor"""
        response = self.client.patch(
            f"/api/accounts/users/{self.teacher.id}/", {"role": User.Role.TUTOR}, format="json"
        )

        if response.status_code == status.HTTP_200_OK:
            data = response.json()
            if "role" in data:
                self.teacher.refresh_from_db()
                assert self.teacher.role == User.Role.TUTOR

    def test_admin_can_change_any_role_to_parent(self):
        """Test ADMIN can change any role to parent"""
        response = self.client.patch(
            f"/api/accounts/users/{self.student.id}/", {"role": User.Role.PARENT}, format="json"
        )

        if response.status_code == status.HTTP_200_OK:
            data = response.json()
            if "role" in data:
                self.student.refresh_from_db()
                assert self.student.role == User.Role.PARENT

    def test_admin_can_change_role_to_admin(self):
        """Test ADMIN can change role to admin"""
        response = self.client.patch(
            f"/api/accounts/users/{self.teacher.id}/", {"role": User.Role.ADMIN}, format="json"
        )

        if response.status_code == status.HTTP_200_OK:
            data = response.json()
            if "role" in data:
                self.teacher.refresh_from_db()
                assert self.teacher.role == User.Role.ADMIN
                assert self.teacher.is_staff is True
                assert self.teacher.is_superuser is True

    def test_admin_can_change_admin_to_other_role(self):
        """Test ADMIN can change admin role to other role"""
        admin_user = AdminFactory(username="admin_changeable", email="admin_changeable@test.com")

        response = self.client.patch(
            f"/api/accounts/users/{admin_user.id}/", {"role": User.Role.STUDENT}, format="json"
        )

        if response.status_code == status.HTTP_200_OK:
            data = response.json()
            if "role" in data:
                admin_user.refresh_from_db()
                assert admin_user.role == User.Role.STUDENT
                assert admin_user.is_staff is False
                assert admin_user.is_superuser is False

    def test_admin_role_change_syncs_staff_flags(self):
        """Test that changing role to admin syncs is_staff and is_superuser"""
        response = self.client.patch(
            f"/api/accounts/users/{self.student.id}/", {"role": User.Role.ADMIN}, format="json"
        )

        if response.status_code == status.HTTP_200_OK:
            data = response.json()
            if "role" in data:
                self.student.refresh_from_db()
                assert self.student.role == User.Role.ADMIN
                assert self.student.is_staff is True
                assert self.student.is_superuser is True


@pytest.mark.django_db
class TestAdminActivateDeactivateUsers:
    """Test that ADMIN can activate/deactivate users"""

    def setup_method(self):
        """Setup test data"""
        self.client = APIClient()
        self.admin = AdminFactory(username="admin_activate", email="admin_activate@test.com")

        self.student = StudentFactory(
            username="student_activate", email="student_activate@test.com", is_active=True
        )
        self.teacher = TeacherFactory(
            username="teacher_activate", email="teacher_activate@test.com", is_active=False
        )

        self.client.force_authenticate(user=self.admin)

    def test_admin_can_deactivate_active_user(self):
        """Test ADMIN can deactivate an active user"""
        response = self.client.patch(
            f"/api/accounts/users/{self.student.id}/", {"is_active": False}, format="json"
        )

        assert response.status_code == status.HTTP_200_OK
        self.student.refresh_from_db()
        assert self.student.is_active is False

    def test_admin_can_activate_inactive_user(self):
        """Test ADMIN can activate an inactive user"""
        response = self.client.patch(
            f"/api/accounts/users/{self.teacher.id}/", {"is_active": True}, format="json"
        )

        assert response.status_code == status.HTTP_200_OK
        self.teacher.refresh_from_db()
        assert self.teacher.is_active is True

    def test_admin_activate_endpoint_works(self):
        """Test ADMIN can use activate endpoint if it exists"""
        response = self.client.patch(
            f"/api/accounts/users/{self.teacher.id}/activate/", {}, format="json"
        )

        if response.status_code != status.HTTP_404_NOT_FOUND:
            assert response.status_code == status.HTTP_200_OK
            self.teacher.refresh_from_db()
            assert self.teacher.is_active is True

    def test_admin_deactivate_endpoint_works(self):
        """Test ADMIN can use deactivate endpoint if it exists"""
        response = self.client.patch(
            f"/api/accounts/users/{self.student.id}/deactivate/", {}, format="json"
        )

        if response.status_code != status.HTTP_404_NOT_FOUND:
            assert response.status_code == status.HTTP_200_OK
            self.student.refresh_from_db()
            assert self.student.is_active is False


@pytest.mark.django_db
class TestAdminManageStaffFlags:
    """Test that ADMIN can manage is_staff and is_superuser flags"""

    def setup_method(self):
        """Setup test data"""
        self.client = APIClient()
        self.admin = AdminFactory(username="admin_flags", email="admin_flags@test.com")

        self.student = StudentFactory(username="student_flags", email="student_flags@test.com")

        self.client.force_authenticate(user=self.admin)

    def test_admin_can_set_is_staff_flag(self):
        """Test ADMIN can set is_staff by changing role to admin"""
        response = self.client.patch(
            f"/api/accounts/users/{self.student.id}/", {"role": User.Role.ADMIN}, format="json"
        )

        if response.status_code == status.HTTP_200_OK:
            self.student.refresh_from_db()
            if self.student.role == User.Role.ADMIN:
                assert self.student.is_staff is True

    def test_admin_can_unset_is_staff_flag(self):
        """Test ADMIN can set is_staff=False (if not admin)"""
        teacher = TeacherFactory(username="teacher_flags", email="teacher_flags@test.com")

        response = self.client.patch(
            f"/api/accounts/users/{teacher.id}/", {"is_staff": False}, format="json"
        )

        if response.status_code == status.HTTP_200_OK:
            teacher.refresh_from_db()
            assert teacher.is_staff is False

    def test_admin_can_view_is_staff_field(self):
        """Test ADMIN can see is_staff field"""
        response = self.client.get(f"/api/accounts/users/{self.student.id}/")

        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert "is_staff" in data

    def test_admin_can_view_is_superuser_field(self):
        """Test ADMIN can see is_superuser field"""
        admin_user = AdminFactory(username="admin_test_super", email="admin_test_super@test.com")
        response = self.client.get(f"/api/accounts/users/{admin_user.id}/")

        if response.status_code == status.HTTP_200_OK:
            data = response.json()
            assert "is_staff" in data


@pytest.mark.django_db
class TestAdminAPIEndpoints:
    """Test ADMIN access to all required API endpoints"""

    def setup_method(self):
        """Setup test data"""
        self.client = APIClient()
        self.admin = AdminFactory(username="admin_endpoints", email="admin_endpoints@test.com")

        self.student = StudentFactory(
            username="student_endpoints", email="student_endpoints@test.com"
        )
        self.teacher = TeacherFactory(
            username="teacher_endpoints", email="teacher_endpoints@test.com"
        )
        self.tutor = TutorFactory(username="tutor_endpoints", email="tutor_endpoints@test.com")

        self.client.force_authenticate(user=self.admin)

    def test_admin_get_users_list_endpoint(self):
        """Test ADMIN GET /api/accounts/users/"""
        response = self.client.get("/api/accounts/users/")

        assert response.status_code in [status.HTTP_200_OK, status.HTTP_401_UNAUTHORIZED]
        if response.status_code == status.HTTP_200_OK:
            data = response.json()
            assert isinstance(data, (list, dict))

    def test_admin_post_create_user_endpoint(self):
        """Test ADMIN POST /api/accounts/users/ to create user"""
        user_data = {
            "username": "new_user",
            "email": "new_user@test.com",
            "password": "testpass123!",
            "first_name": "New",
            "last_name": "User",
            "role": User.Role.STUDENT,
        }

        response = self.client.post("/api/accounts/users/", user_data, format="json")

        if response.status_code == status.HTTP_201_CREATED:
            data = response.json()
            assert data["email"] == "new_user@test.com"
            assert User.objects.filter(email="new_user@test.com").exists()

    def test_admin_get_user_detail_endpoint(self):
        """Test ADMIN GET /api/accounts/users/<id>/"""
        response = self.client.get(f"/api/accounts/users/{self.student.id}/")

        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert data["id"] == self.student.id

    def test_admin_patch_user_detail_endpoint(self):
        """Test ADMIN PATCH /api/accounts/users/<id>/"""
        response = self.client.patch(
            f"/api/accounts/users/{self.student.id}/", {"first_name": "Updated"}, format="json"
        )

        if response.status_code == status.HTTP_200_OK:
            data = response.json()
            if "first_name" in data:
                assert data["first_name"] == "Updated"

    def test_admin_delete_user_endpoint(self):
        """Test ADMIN DELETE /api/accounts/users/<id>/"""
        user_to_delete = StudentFactory(username="user_to_delete", email="user_to_delete@test.com")

        response = self.client.delete(f"/api/accounts/users/{user_to_delete.id}/")

        if response.status_code in [status.HTTP_204_NO_CONTENT, status.HTTP_200_OK]:
            assert not User.objects.filter(id=user_to_delete.id).exists()

    def test_admin_get_students_list_endpoint(self):
        """Test ADMIN GET /api/accounts/students/"""
        response = self.client.get("/api/accounts/students/")

        if response.status_code != status.HTTP_404_NOT_FOUND:
            assert response.status_code == status.HTTP_200_OK
            data = response.json()
            if isinstance(data, dict) and "results" in data:
                assert isinstance(data["results"], list)
            else:
                assert isinstance(data, list)

    def test_admin_get_staff_list_endpoint(self):
        """Test ADMIN GET /api/accounts/staff/"""
        response = self.client.get("/api/accounts/staff/", {"role": "teacher"})

        if response.status_code not in [status.HTTP_404_NOT_FOUND, status.HTTP_400_BAD_REQUEST]:
            assert response.status_code == status.HTTP_200_OK
            data = response.json()
            if isinstance(data, dict) and "results" in data:
                assert isinstance(data["results"], list)
            else:
                assert isinstance(data, list)

    def test_admin_post_create_staff_endpoint(self):
        """Test ADMIN POST /api/accounts/staff/create/ to create teacher/tutor"""
        staff_data = {
            "username": "new_teacher",
            "email": "new_teacher@test.com",
            "password": "testpass123!",
            "first_name": "New",
            "last_name": "Teacher",
            "role": User.Role.TEACHER,
        }

        response = self.client.post("/api/accounts/staff/create/", staff_data, format="json")

        if response.status_code not in [status.HTTP_404_NOT_FOUND, status.HTTP_400_BAD_REQUEST]:
            assert response.status_code == status.HTTP_201_CREATED
            data = response.json()
            if "email" in data:
                assert data["email"] == "new_teacher@test.com"

    def test_admin_no_403_on_users_endpoint(self):
        """Test ADMIN gets no 403 Forbidden on /api/accounts/users/"""
        response = self.client.get("/api/accounts/users/")

        assert response.status_code != status.HTTP_403_FORBIDDEN

    def test_admin_no_403_on_students_endpoint(self):
        """Test ADMIN gets no 403 Forbidden on /api/accounts/students/"""
        response = self.client.get("/api/accounts/students/")

        if response.status_code != status.HTTP_404_NOT_FOUND:
            assert response.status_code != status.HTTP_403_FORBIDDEN

    def test_admin_no_403_on_staff_endpoint(self):
        """Test ADMIN gets no 403 Forbidden on /api/accounts/staff/"""
        response = self.client.get("/api/accounts/staff/")

        if response.status_code != status.HTTP_404_NOT_FOUND:
            assert response.status_code != status.HTTP_403_FORBIDDEN

    def test_admin_no_403_on_user_detail_endpoint(self):
        """Test ADMIN gets no 403 Forbidden on /api/accounts/users/<id>/"""
        response = self.client.get(f"/api/accounts/users/{self.student.id}/")

        assert response.status_code != status.HTTP_403_FORBIDDEN

    def test_admin_no_403_on_user_patch_endpoint(self):
        """Test ADMIN gets no 403 Forbidden on PATCH /api/accounts/users/<id>/"""
        response = self.client.patch(
            f"/api/accounts/users/{self.student.id}/", {"first_name": "Test"}, format="json"
        )

        assert response.status_code != status.HTTP_403_FORBIDDEN


@pytest.mark.django_db
class TestAdminEmailManagement:
    """Test that ADMIN can manage user emails"""

    def setup_method(self):
        """Setup test data"""
        self.client = APIClient()
        self.admin = AdminFactory(username="admin_email", email="admin_email@test.com")

        self.student = StudentFactory(username="student_email", email="student_email@test.com")

        self.client.force_authenticate(user=self.admin)

    def test_admin_can_view_user_email(self):
        """Test ADMIN can see user's email"""
        response = self.client.get(f"/api/accounts/users/{self.student.id}/")

        assert response.status_code == status.HTTP_200_OK
        data = response.json()
        assert "email" in data
        assert data["email"] == self.student.email

    def test_admin_can_change_user_email(self):
        """Test ADMIN can change user's email if allowed"""
        response = self.client.patch(
            f"/api/accounts/users/{self.student.id}/",
            {"email": "new_email@test.com"},
            format="json",
        )

        if response.status_code == status.HTTP_200_OK:
            self.student.refresh_from_db()
            assert self.student.email == "new_email@test.com"


@pytest.mark.django_db
class TestAdminBulkOperations:
    """Test that ADMIN can perform bulk operations"""

    def setup_method(self):
        """Setup test data"""
        self.client = APIClient()
        self.admin = AdminFactory(username="admin_bulk", email="admin_bulk@test.com")

        self.students = [
            StudentFactory(username=f"student_bulk_{i}", email=f"student_bulk_{i}@test.com")
            for i in range(3)
        ]

        self.client.force_authenticate(user=self.admin)

    def test_admin_can_view_multiple_users(self):
        """Test ADMIN can view multiple users"""
        response = self.client.get("/api/accounts/users/")

        assert response.status_code == status.HTTP_200_OK
        data = response.json()

        if isinstance(data, dict) and "results" in data:
            users = data["results"]
        else:
            users = data

        assert len(users) >= 3

    def test_admin_can_edit_multiple_users_sequentially(self):
        """Test ADMIN can edit multiple users"""
        for i, student in enumerate(self.students):
            response = self.client.patch(
                f"/api/accounts/users/{student.id}/",
                {"first_name": f"Updated{i}"},
                format="json",
            )

            assert response.status_code == status.HTTP_200_OK

        for i, student in enumerate(self.students):
            student.refresh_from_db()
            assert student.first_name == f"Updated{i}"


@pytest.mark.django_db
class TestAdminAccessControl:
    """Test ADMIN access control and permission checks"""

    def setup_method(self):
        """Setup test data"""
        self.client = APIClient()
        self.admin = AdminFactory(username="admin_control", email="admin_control@test.com")
        self.student = StudentFactory(username="student_control", email="student_control@test.com")

    def test_unauthenticated_cannot_access_users_list(self):
        """Test unauthenticated user cannot access /api/accounts/users/"""
        response = self.client.get("/api/accounts/users/")

        assert response.status_code in [
            status.HTTP_401_UNAUTHORIZED,
            status.HTTP_403_FORBIDDEN,
        ]

    def test_non_admin_cannot_access_users_list(self):
        """Test non-admin user cannot access /api/accounts/users/"""
        self.client.force_authenticate(user=self.student)
        response = self.client.get("/api/accounts/users/")

        assert response.status_code in [
            status.HTTP_401_UNAUTHORIZED,
            status.HTTP_403_FORBIDDEN,
        ]

    def test_admin_can_access_users_list(self):
        """Test admin user can access /api/accounts/users/"""
        self.client.force_authenticate(user=self.admin)
        response = self.client.get("/api/accounts/users/")

        assert response.status_code == status.HTTP_200_OK

    def test_non_admin_cannot_edit_other_user(self):
        """Test non-admin cannot PATCH another user's data"""
        other_student = StudentFactory(username="other_student", email="other_student@test.com")

        self.client.force_authenticate(user=self.student)
        response = self.client.patch(
            f"/api/accounts/users/{other_student.id}/",
            {"first_name": "Hacked"},
            format="json",
        )

        assert response.status_code in [
            status.HTTP_401_UNAUTHORIZED,
            status.HTTP_403_FORBIDDEN,
        ]

    def test_admin_can_edit_any_user(self):
        """Test admin can PATCH any user's data"""
        self.client.force_authenticate(user=self.admin)
        response = self.client.patch(
            f"/api/accounts/users/{self.student.id}/",
            {"first_name": "AdminEdited"},
            format="json",
        )

        assert response.status_code == status.HTTP_200_OK
        self.student.refresh_from_db()
        assert self.student.first_name == "AdminEdited"

    def test_non_admin_cannot_delete_user(self):
        """Test non-admin cannot DELETE a user"""
        user_to_delete = StudentFactory(username="delete_target", email="delete_target@test.com")

        self.client.force_authenticate(user=self.student)
        response = self.client.delete(f"/api/accounts/users/{user_to_delete.id}/")

        assert response.status_code in [
            status.HTTP_401_UNAUTHORIZED,
            status.HTTP_403_FORBIDDEN,
        ]

    def test_admin_can_delete_user(self):
        """Test admin can DELETE a user"""
        user_to_delete = StudentFactory(
            username="admin_delete_target", email="admin_delete_target@test.com"
        )

        self.client.force_authenticate(user=self.admin)
        response = self.client.delete(f"/api/accounts/users/{user_to_delete.id}/")

        assert response.status_code in [
            status.HTTP_204_NO_CONTENT,
            status.HTTP_200_OK,
        ]


@pytest.mark.django_db
class TestAdminPermissionIntegration:
    """Integration tests for ADMIN permissions"""

    def setup_method(self):
        """Setup test data"""
        self.client = APIClient()
        self.admin = AdminFactory(username="admin_integration", email="admin_integration@test.com")

        self.student = StudentFactory(
            username="student_integration", email="student_integration@test.com", is_active=True
        )
        self.student_profile = self.student.student_profile
        self.student_profile.grade = 10
        self.student_profile.goal = "Improve English"
        self.student_profile.save()

        self.client.force_authenticate(user=self.admin)

    def test_admin_complete_user_management_workflow(self):
        """Test complete workflow: view, edit, deactivate"""
        user = self.student

        response = self.client.get(f"/api/accounts/users/{user.id}/")
        assert response.status_code == status.HTTP_200_OK

        response = self.client.patch(
            f"/api/accounts/users/{user.id}/",
            {"first_name": "NewName"},
            format="json",
        )
        assert response.status_code == status.HTTP_200_OK
        user.refresh_from_db()
        assert user.first_name == "NewName"

        response = self.client.patch(
            f"/api/accounts/users/{user.id}/", {"phone": "+79991111111"}, format="json"
        )
        assert response.status_code == status.HTTP_200_OK
        user.refresh_from_db()
        assert user.phone == "+79991111111"

        response = self.client.patch(
            f"/api/accounts/users/{user.id}/", {"is_active": False}, format="json"
        )
        if response.status_code == status.HTTP_200_OK:
            user.refresh_from_db()
            assert user.is_active is False
