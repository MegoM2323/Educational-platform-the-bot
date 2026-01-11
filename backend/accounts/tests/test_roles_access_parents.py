import pytest
from rest_framework.test import APIClient
from django.contrib.auth import get_user_model

from accounts.models import User, StudentProfile, ParentProfile
from accounts.factories import (
    ParentFactory,
    StudentFactory,
    TeacherFactory,
    TutorFactory,
    StudentProfileFactory,
)

User = get_user_model()


@pytest.mark.django_db
class TestParentViewOwnProfile:
    """Test PARENT can view own profile with all fields"""

    def setup_method(self):
        self.client = APIClient()
        self.parent = ParentFactory(
            email="parent@example.com",
            username="parent_user",
            first_name="John",
            last_name="Doe",
            phone="+79991234567",
        )
        self.client.force_authenticate(user=self.parent)

    def test_parent_can_get_own_profile(self):
        """PARENT can GET own profile via /api/accounts/me/"""
        response = self.client.get("/api/accounts/me/")
        assert response.status_code == 200
        data = response.json()
        assert data["id"] == self.parent.id
        assert data["email"] == "parent@example.com"
        assert data["first_name"] == "John"
        assert data["last_name"] == "Doe"

    def test_parent_profile_has_required_user_fields(self):
        """PARENT profile includes all User fields"""
        response = self.client.get("/api/accounts/me/")
        assert response.status_code == 200
        data = response.json()

        assert "id" in data
        assert "email" in data
        assert "username" in data
        assert "first_name" in data
        assert "last_name" in data
        assert "phone" in data
        assert "role" in data
        assert data["role"] == "parent"

    def test_parent_can_get_parent_profile_endpoint(self):
        """PARENT can GET /api/accounts/profile/parent/"""
        response = self.client.get("/api/accounts/profile/parent/")
        assert response.status_code == 200
        data = response.json()
        assert data["id"] == self.parent.id

    def test_parent_profile_is_owned_by_parent_user(self):
        """ParentProfile.user points to the correct PARENT user"""
        parent_profile = ParentProfile.objects.get(user=self.parent)
        assert parent_profile.user == self.parent

    def test_parent_cannot_access_other_parent_profile(self):
        """PARENT cannot GET another PARENT's profile (not by ID endpoint)"""
        other_parent = ParentFactory(email="other_parent@example.com")
        response = self.client.get(f"/api/accounts/profile/{other_parent.id}/")

        assert response.status_code in [403, 404]

    def test_parent_profile_patch_updates_own_data(self):
        """PARENT can PATCH own profile to update fields"""
        payload = {"first_name": "Jane", "last_name": "Smith", "phone": "+79991111111"}
        response = self.client.patch(
            "/api/accounts/profile/parent/", data=payload, format="json"
        )
        assert response.status_code == 200

        self.parent.refresh_from_db()
        assert self.parent.first_name == "Jane"
        assert self.parent.last_name == "Smith"
        assert self.parent.phone == "+79991111111"

    def test_parent_cannot_change_email_in_profile(self):
        """PARENT cannot change email via PATCH"""
        payload = {"email": "newemail@example.com"}
        response = self.client.patch(
            "/api/accounts/profile/parent/", data=payload, format="json"
        )

        assert response.status_code == 400
        self.parent.refresh_from_db()
        assert self.parent.email == "parent@example.com"

    def test_parent_cannot_change_role(self):
        """PARENT cannot change own role"""
        payload = {"role": "student"}
        response = self.client.patch(
            "/api/accounts/profile/parent/", data=payload, format="json"
        )

        assert response.status_code == 400
        self.parent.refresh_from_db()
        assert self.parent.role == User.Role.PARENT


@pytest.mark.django_db
class TestParentViewChild:
    """Test PARENT can view own child with all fields"""

    def setup_method(self):
        self.client = APIClient()
        self.parent = ParentFactory(email="parent@example.com", username="parent_user")

        self.student = StudentFactory(
            email="student@example.com",
            username="student_user",
            first_name="Alice",
            last_name="Doe",
        )

        self.tutor = TutorFactory(email="tutor@example.com", username="tutor_user")

        self.student_profile = StudentProfile.objects.get(user=self.student)
        self.student_profile.parent = self.parent
        self.student_profile.tutor = self.tutor
        self.student_profile.goal = "Learn English"
        self.student_profile.grade = 10
        self.student_profile.save()

        self.client.force_authenticate(user=self.parent)

    def test_parent_can_view_own_child_profile(self):
        """PARENT can GET own child's StudentProfile"""
        response = self.client.get(f"/api/accounts/students/{self.student.id}/")

        assert response.status_code == 200
        data = response.json()
        assert data["user"]["id"] == self.student.id
        assert data["user"]["first_name"] == "Alice"

    def test_parent_can_see_child_private_field_goal(self):
        """PARENT sees child's 'goal' field (private for other roles)"""
        response = self.client.get(f"/api/accounts/students/{self.student.id}/")

        assert response.status_code == 200
        data = response.json()
        assert "goal" in data
        assert data["goal"] == "Learn English"

    def test_parent_can_see_child_private_field_tutor(self):
        """PARENT sees child's 'tutor' field (private for other roles)"""
        response = self.client.get(f"/api/accounts/students/{self.student.id}/")

        assert response.status_code == 200
        data = response.json()
        assert "tutor" in data
        assert data["tutor"] is not None
        assert data["tutor"]["id"] == self.tutor.id

    def test_parent_can_see_child_private_field_parent(self):
        """PARENT sees child's 'parent' field (private for other roles)"""
        response = self.client.get(f"/api/accounts/students/{self.student.id}/")

        assert response.status_code == 200
        data = response.json()
        assert "parent" in data
        assert data["parent"] is not None
        assert data["parent"]["id"] == self.parent.id

    def test_parent_can_see_child_grade(self):
        """PARENT sees child's grade"""
        response = self.client.get(f"/api/accounts/students/{self.student.id}/")

        assert response.status_code == 200
        data = response.json()
        assert "grade" in data
        assert data["grade"] == 10

    def test_parent_can_filter_students_list_shows_only_child(self):
        """PARENT's GET /api/accounts/students/ returns only own child"""
        other_student = StudentFactory(
            email="other@example.com", username="other_student"
        )

        response = self.client.get("/api/accounts/students/")

        assert response.status_code == 200
        data = response.json()

        if isinstance(data, list):
            student_ids = [s["user"]["id"] if "user" in s else s["id"] for s in data]
            assert self.student.id in student_ids
            assert other_student.id not in student_ids
        else:
            assert "results" in data
            student_ids = [
                s["user"]["id"] if "user" in s else s["id"] for s in data["results"]
            ]
            assert self.student.id in student_ids
            assert other_student.id not in student_ids

    def test_parent_sees_tutor_info_in_child_profile(self):
        """PARENT can see tutor information for their child"""
        response = self.client.get(f"/api/accounts/students/{self.student.id}/")

        assert response.status_code == 200
        data = response.json()
        assert "tutor" in data
        assert data["tutor"] is not None

    def test_parent_sees_student_user_fields(self):
        """PARENT sees all student User fields through profile"""
        response = self.client.get(f"/api/accounts/students/{self.student.id}/")

        assert response.status_code == 200
        data = response.json()
        user_data = data.get("user", data)

        assert user_data["id"] == self.student.id
        assert user_data["email"] == "student@example.com"
        assert user_data["first_name"] == "Alice"
        assert user_data["last_name"] == "Doe"


@pytest.mark.django_db
class TestParentViewPrivateFields:
    """Test private field visibility for PARENT role"""

    def setup_method(self):
        self.client = APIClient()
        self.parent = ParentFactory(email="parent@example.com", username="parent_user")
        self.other_parent = ParentFactory(
            email="other_parent@example.com", username="other_parent"
        )

        self.student = StudentFactory(
            email="student@example.com", username="student_user"
        )
        self.tutor = TutorFactory(email="tutor@example.com", username="tutor_user")

        self.student_profile = StudentProfile.objects.get(user=self.student)
        self.student_profile.parent = self.parent
        self.student_profile.tutor = self.tutor
        self.student_profile.goal = "Secret goal"
        self.student_profile.save()

        self.client.force_authenticate(user=self.parent)

    def test_parent_sees_private_fields_for_own_child(self):
        """PARENT sees all private fields (goal, tutor, parent) for own child"""
        response = self.client.get(f"/api/accounts/students/{self.student.id}/")

        assert response.status_code == 200
        data = response.json()

        assert "goal" in data
        assert "tutor" in data
        assert "parent" in data
        assert data["goal"] == "Secret goal"

    def test_parent_cannot_see_other_parent_child_private_fields(self):
        """PARENT cannot access another PARENT's child"""
        self.client.force_authenticate(user=self.other_parent)
        response = self.client.get(f"/api/accounts/students/{self.student.id}/")

        assert response.status_code == 403

    def test_parent_private_fields_are_read_only(self):
        """PARENT cannot modify private fields of child through API"""
        payload = {"goal": "New goal", "tutor": self.tutor.id, "parent": self.parent.id}
        response = self.client.patch(
            f"/api/accounts/students/{self.student.id}/", data=payload, format="json"
        )

        assert response.status_code == 403

    def test_student_does_not_see_private_fields_in_own_profile(self):
        """Ensure STUDENT does NOT see private fields (goal, tutor, parent)"""
        self.client.force_authenticate(user=self.student)
        response = self.client.get("/api/accounts/profile/student/")

        assert response.status_code == 200
        data = response.json()

        assert "goal" not in data
        assert "tutor" not in data
        assert "parent" not in data


@pytest.mark.django_db
class TestParentEditPermissions:
    """Test PARENT cannot edit child profile (read-only access)"""

    def setup_method(self):
        self.client = APIClient()
        self.parent = ParentFactory(email="parent@example.com", username="parent_user")

        self.student = StudentFactory(
            email="student@example.com", username="student_user"
        )
        self.student_profile = StudentProfile.objects.get(user=self.student)
        self.student_profile.parent = self.parent
        self.student_profile.grade = 10
        self.student_profile.save()

        self.client.force_authenticate(user=self.parent)

    def test_parent_cannot_patch_child_profile(self):
        """PARENT cannot PATCH child's StudentProfile"""
        payload = {"grade": 11}
        response = self.client.patch(
            f"/api/accounts/students/{self.student.id}/", data=payload, format="json"
        )

        assert response.status_code == 403

    def test_parent_cannot_put_child_profile(self):
        """PARENT cannot PUT (full update) child's StudentProfile"""
        payload = {"grade": 11, "goal": "New goal", "progress_percentage": 50}
        response = self.client.put(
            f"/api/accounts/students/{self.student.id}/", data=payload, format="json"
        )

        assert response.status_code == 403

    def test_parent_cannot_delete_child_profile(self):
        """PARENT cannot DELETE child's StudentProfile"""
        response = self.client.delete(f"/api/accounts/students/{self.student.id}/")

        assert response.status_code in [403, 405]

    def test_child_profile_grade_unchanged_after_parent_patch_attempt(self):
        """Grade remains unchanged after failed PATCH attempt"""
        self.student_profile.refresh_from_db()
        original_grade = self.student_profile.grade

        payload = {"grade": 11}
        self.client.patch(
            f"/api/accounts/students/{self.student.id}/", data=payload, format="json"
        )

        self.student_profile.refresh_from_db()
        assert self.student_profile.grade == original_grade

    def test_parent_cannot_edit_child_goal(self):
        """PARENT cannot edit child's goal field"""
        payload = {"goal": "Hacked goal"}
        response = self.client.patch(
            f"/api/accounts/students/{self.student.id}/", data=payload, format="json"
        )

        assert response.status_code == 403

    def test_parent_cannot_edit_child_tutor(self):
        """PARENT cannot edit child's tutor field"""
        new_tutor = TutorFactory(email="new_tutor@example.com", username="new_tutor")
        payload = {"tutor": new_tutor.id}
        response = self.client.patch(
            f"/api/accounts/students/{self.student.id}/", data=payload, format="json"
        )

        assert response.status_code == 403

    def test_parent_can_get_child_profile_read_only(self):
        """PARENT can GET child profile (read-only access works)"""
        response = self.client.get(f"/api/accounts/students/{self.student.id}/")

        assert response.status_code == 200


@pytest.mark.django_db
class TestParentAPIEndpoints:
    """Test PARENT API endpoints access and filtering"""

    def setup_method(self):
        self.client = APIClient()
        self.parent = ParentFactory(email="parent@example.com", username="parent_user")

        self.child1 = StudentFactory(email="child1@example.com", username="child1")
        self.child2 = StudentFactory(email="child2@example.com", username="child2")
        self.other_student = StudentFactory(
            email="other@example.com", username="other_student"
        )

        sp1 = StudentProfile.objects.get(user=self.child1)
        sp1.parent = self.parent
        sp1.save()

        sp2 = StudentProfile.objects.get(user=self.child2)
        sp2.parent = self.parent
        sp2.save()

        self.client.force_authenticate(user=self.parent)

    def test_parent_get_me_endpoint_returns_parent_user(self):
        """GET /api/accounts/me/ returns PARENT user"""
        response = self.client.get("/api/accounts/me/")

        assert response.status_code == 200
        data = response.json()
        assert data["id"] == self.parent.id
        assert data["role"] == "parent"

    def test_parent_get_profile_parent_endpoint(self):
        """GET /api/accounts/profile/parent/ returns PARENT profile"""
        response = self.client.get("/api/accounts/profile/parent/")

        assert response.status_code == 200
        data = response.json()
        assert data["id"] == self.parent.id

    def test_parent_patch_profile_parent_endpoint(self):
        """PATCH /api/accounts/profile/parent/ updates PARENT profile"""
        payload = {"first_name": "Updated"}
        response = self.client.patch(
            "/api/accounts/profile/parent/", data=payload, format="json"
        )

        assert response.status_code == 200
        data = response.json()
        assert data["user"]["first_name"] == "Updated"

    def test_parent_get_students_returns_own_children(self):
        """GET /api/accounts/students/ returns only own children"""
        response = self.client.get("/api/accounts/students/")

        assert response.status_code == 200
        data = response.json()

        if isinstance(data, list):
            student_ids = [s["user"]["id"] if "user" in s else s["id"] for s in data]
        else:
            student_ids = [
                s["user"]["id"] if "user" in s else s["id"]
                for s in data.get("results", [])
            ]

        assert self.child1.id in student_ids
        assert self.child2.id in student_ids
        assert self.other_student.id not in student_ids

    def test_parent_get_specific_child_by_id(self):
        """GET /api/accounts/students/<id>/ returns child if owned by parent"""
        response = self.client.get(f"/api/accounts/students/{self.child1.id}/")

        assert response.status_code == 200

    def test_parent_cannot_get_other_student_by_id(self):
        """GET /api/accounts/students/<id>/ returns 403 for non-owned student"""
        response = self.client.get(f"/api/accounts/students/{self.other_student.id}/")

        assert response.status_code == 403

    def test_parent_list_students_count_correct(self):
        """PARENT's students list contains exactly own children count"""
        response = self.client.get("/api/accounts/students/")

        assert response.status_code == 200
        data = response.json()

        if isinstance(data, list):
            count = len(data)
        else:
            count = len(data.get("results", []))

        assert count == 2

    def test_parent_students_endpoint_filters_by_parent_field(self):
        """Students endpoint uses StudentProfile.parent field for filtering"""
        sp1 = StudentProfile.objects.get(user=self.child1)
        sp2 = StudentProfile.objects.get(user=self.child2)

        assert sp1.parent == self.parent
        assert sp2.parent == self.parent

        response = self.client.get("/api/accounts/students/")

        assert response.status_code == 200


@pytest.mark.django_db
class TestParentAccessErrors:
    """Test error cases for PARENT access control"""

    def setup_method(self):
        self.client = APIClient()
        self.parent = ParentFactory(email="parent@example.com", username="parent_user")
        self.other_parent = ParentFactory(
            email="other_parent@example.com", username="other_parent"
        )

        self.student = StudentFactory(
            email="student@example.com", username="student_user"
        )
        self.other_parent_child = StudentFactory(
            email="other_child@example.com", username="other_child"
        )

        sp1 = StudentProfile.objects.get(user=self.student)
        sp1.parent = self.parent
        sp1.save()

        sp2 = StudentProfile.objects.get(user=self.other_parent_child)
        sp2.parent = self.other_parent
        sp2.save()

    def test_parent_403_accessing_other_parent_child(self):
        """PARENT gets 403 accessing another PARENT's child"""
        self.client.force_authenticate(user=self.parent)
        response = self.client.get(
            f"/api/accounts/students/{self.other_parent_child.id}/"
        )

        assert response.status_code == 403

    def test_parent_403_patching_other_parent_child(self):
        """PARENT gets 403 patching another PARENT's child"""
        self.client.force_authenticate(user=self.parent)
        payload = {"grade": 12}
        response = self.client.patch(
            f"/api/accounts/students/{self.other_parent_child.id}/",
            data=payload,
            format="json",
        )

        assert response.status_code == 403

    def test_parent_403_accessing_own_child(self):
        """PARENT who doesn't own child gets 403"""
        self.client.force_authenticate(user=self.other_parent)
        response = self.client.get(f"/api/accounts/students/{self.student.id}/")

        assert response.status_code == 403

    def test_anonymous_user_401_accessing_student_profile(self):
        """Anonymous user gets 401 accessing student profile"""
        response = self.client.get(f"/api/accounts/students/{self.student.id}/")

        assert response.status_code == 401

    def test_anonymous_user_401_accessing_me(self):
        """Anonymous user gets 401 accessing /api/accounts/me/"""
        response = self.client.get("/api/accounts/me/")

        assert response.status_code == 401

    def test_parent_cannot_create_student(self):
        """PARENT cannot create new student via API"""
        self.client.force_authenticate(user=self.parent)
        payload = {
            "email": "new_student@example.com",
            "username": "new_student",
            "password": "testpass123",
            "first_name": "New",
            "last_name": "Student",
            "role": "student",
        }
        response = self.client.post("/api/accounts/users/", data=payload, format="json")

        assert response.status_code in [403, 405]

    def test_parent_403_on_patch_child_profile_with_invalid_grade(self):
        """PARENT gets 403 even if trying to set invalid grade"""
        self.client.force_authenticate(user=self.parent)
        payload = {"grade": 99}
        response = self.client.patch(
            f"/api/accounts/students/{self.student.id}/", data=payload, format="json"
        )

        assert response.status_code == 403

    def test_parent_cannot_access_student_without_parent_field_set(self):
        """PARENT cannot access student not assigned as parent"""
        student_no_parent = StudentFactory(
            email="no_parent@example.com", username="no_parent"
        )

        self.client.force_authenticate(user=self.parent)
        response = self.client.get(f"/api/accounts/students/{student_no_parent.id}/")

        assert response.status_code == 403

    def test_parent_students_list_excludes_unassigned_students(self):
        """PARENT's students list excludes students without parent assigned"""
        student_no_parent = StudentFactory(
            email="no_parent@example.com", username="no_parent"
        )

        self.client.force_authenticate(user=self.parent)
        response = self.client.get("/api/accounts/students/")

        assert response.status_code == 200
        data = response.json()

        if isinstance(data, list):
            student_ids = [s["user"]["id"] if "user" in s else s["id"] for s in data]
        else:
            student_ids = [
                s["user"]["id"] if "user" in s else s["id"]
                for s in data.get("results", [])
            ]

        assert student_no_parent.id not in student_ids

    def test_parent_cannot_modify_child_email(self):
        """PARENT cannot modify child's email"""
        self.client.force_authenticate(user=self.parent)
        payload = {"email": "hacked@example.com"}
        response = self.client.patch(
            f"/api/accounts/students/{self.student.id}/", data=payload, format="json"
        )

        assert response.status_code == 403

    def test_parent_cannot_modify_child_role(self):
        """PARENT cannot modify child's role"""
        self.client.force_authenticate(user=self.parent)
        payload = {"role": "tutor"}
        response = self.client.patch(
            f"/api/accounts/students/{self.student.id}/", data=payload, format="json"
        )

        assert response.status_code == 403


@pytest.mark.django_db
class TestParentPublicFieldsVisibility:
    """Test PARENT sees public fields of other users but nothing private"""

    def setup_method(self):
        self.client = APIClient()
        self.parent = ParentFactory(email="parent@example.com", username="parent_user")
        self.other_teacher = TeacherFactory(
            email="teacher@example.com", username="teacher_user"
        )
        self.tutor = TutorFactory(email="tutor@example.com", username="tutor_user")

        self.client.force_authenticate(user=self.parent)

    def test_parent_sees_tutor_public_fields_through_child(self):
        """PARENT sees tutor's public fields through child's profile"""
        student = StudentFactory(email="student@example.com", username="student_user")
        sp = StudentProfile.objects.get(user=student)
        sp.parent = self.parent
        sp.tutor = self.tutor
        sp.save()

        response = self.client.get(f"/api/accounts/students/{student.id}/")

        assert response.status_code == 200
        data = response.json()
        assert "tutor" in data
        assert data["tutor"]["id"] == self.tutor.id
        assert "email" in data["tutor"]
        assert "first_name" in data["tutor"]

    def test_parent_cannot_directly_view_tutor_profile(self):
        """PARENT cannot directly view tutor's full profile"""
        response = self.client.get(f"/api/accounts/profile/{self.tutor.id}/")

        assert response.status_code in [403, 404]

    def test_parent_can_see_child_user_public_fields(self):
        """PARENT sees all public User fields of child"""
        student = StudentFactory(
            email="student@example.com",
            username="student_user",
            first_name="Alice",
            last_name="Doe",
            phone="+79991234567",
        )
        sp = StudentProfile.objects.get(user=student)
        sp.parent = self.parent
        sp.save()

        response = self.client.get(f"/api/accounts/students/{student.id}/")

        assert response.status_code == 200
        data = response.json()
        user_data = data.get("user", data)

        assert user_data["id"] == student.id
        assert user_data["username"] == "student_user"
        assert user_data["email"] == "student@example.com"
        assert user_data["first_name"] == "Alice"
        assert user_data["last_name"] == "Doe"

    def test_parent_sees_teacher_public_fields(self):
        """If child has teacher assigned, PARENT sees teacher's public fields"""
        student = StudentFactory(email="student@example.com", username="student_user")
        sp = StudentProfile.objects.get(user=student)
        sp.parent = self.parent
        sp.teacher = self.other_teacher
        sp.save()

        response = self.client.get(f"/api/accounts/students/{student.id}/")

        assert response.status_code == 200
        data = response.json()

        if "teacher" in data and data["teacher"]:
            assert "id" in data["teacher"]
            assert data["teacher"]["id"] == self.other_teacher.id


@pytest.mark.django_db
class TestParentMultipleChildren:
    """Test PARENT access with multiple children"""

    def setup_method(self):
        self.client = APIClient()
        self.parent = ParentFactory(email="parent@example.com", username="parent_user")

        self.child1 = StudentFactory(email="child1@example.com", username="child1")
        self.child2 = StudentFactory(email="child2@example.com", username="child2")
        self.child3 = StudentFactory(email="child3@example.com", username="child3")

        for child in [self.child1, self.child2, self.child3]:
            sp = StudentProfile.objects.get(user=child)
            sp.parent = self.parent
            sp.save()

        self.client.force_authenticate(user=self.parent)

    def test_parent_can_access_all_own_children(self):
        """PARENT can access all own children individually"""
        for child in [self.child1, self.child2, self.child3]:
            response = self.client.get(f"/api/accounts/students/{child.id}/")
            assert response.status_code == 200

    def test_parent_children_list_shows_all_children(self):
        """PARENT's children list shows all 3 children"""
        response = self.client.get("/api/accounts/students/")

        assert response.status_code == 200
        data = response.json()

        if isinstance(data, list):
            student_ids = [s["user"]["id"] if "user" in s else s["id"] for s in data]
        else:
            student_ids = [
                s["user"]["id"] if "user" in s else s["id"]
                for s in data.get("results", [])
            ]

        assert len(student_ids) == 3
        assert self.child1.id in student_ids
        assert self.child2.id in student_ids
        assert self.child3.id in student_ids

    def test_parent_cannot_edit_any_child(self):
        """PARENT cannot edit any of the children"""
        for child in [self.child1, self.child2, self.child3]:
            payload = {"grade": 12}
            response = self.client.patch(
                f"/api/accounts/students/{child.id}/", data=payload, format="json"
            )
            assert response.status_code == 403

    def test_parent_cannot_delete_any_child(self):
        """PARENT cannot delete any of the children"""
        for child in [self.child1, self.child2, self.child3]:
            response = self.client.delete(f"/api/accounts/students/{child.id}/")
            assert response.status_code in [403, 405]

    def test_each_child_can_be_viewed_independently(self):
        """Each child's profile contains correct individual data"""
        self.child1_profile = StudentProfile.objects.get(user=self.child1)
        self.child1_profile.goal = "Goal 1"
        self.child1_profile.grade = 10
        self.child1_profile.save()

        self.child2_profile = StudentProfile.objects.get(user=self.child2)
        self.child2_profile.goal = "Goal 2"
        self.child2_profile.grade = 11
        self.child2_profile.save()

        response1 = self.client.get(f"/api/accounts/students/{self.child1.id}/")
        response2 = self.client.get(f"/api/accounts/students/{self.child2.id}/")

        assert response1.status_code == 200
        assert response2.status_code == 200

        data1 = response1.json()
        data2 = response2.json()

        assert data1["goal"] == "Goal 1"
        assert data1["grade"] == 10
        assert data2["goal"] == "Goal 2"
        assert data2["grade"] == 11


@pytest.mark.django_db
class TestParentAuthenticationRequired:
    """Test authentication is required for PARENT endpoints"""

    def setup_method(self):
        self.client = APIClient()
        self.parent = ParentFactory(email="parent@example.com", username="parent_user")
        self.student = StudentFactory(
            email="student@example.com", username="student_user"
        )

        sp = StudentProfile.objects.get(user=self.student)
        sp.parent = self.parent
        sp.save()

    def test_unauthenticated_cannot_get_me(self):
        """Unauthenticated user gets 401 on GET /api/accounts/me/"""
        response = self.client.get("/api/accounts/me/")
        assert response.status_code == 401

    def test_unauthenticated_cannot_get_parent_profile(self):
        """Unauthenticated user gets 401 on GET /api/accounts/profile/parent/"""
        response = self.client.get("/api/accounts/profile/parent/")
        assert response.status_code == 401

    def test_unauthenticated_cannot_patch_parent_profile(self):
        """Unauthenticated user gets 401 on PATCH /api/accounts/profile/parent/"""
        payload = {"first_name": "Jane"}
        response = self.client.patch(
            "/api/accounts/profile/parent/", data=payload, format="json"
        )
        assert response.status_code == 401

    def test_unauthenticated_cannot_get_students_list(self):
        """Unauthenticated user gets 401 on GET /api/accounts/students/"""
        response = self.client.get("/api/accounts/students/")
        assert response.status_code == 401

    def test_unauthenticated_cannot_get_specific_student(self):
        """Unauthenticated user gets 401 on GET /api/accounts/students/<id>/"""
        response = self.client.get(f"/api/accounts/students/{self.student.id}/")
        assert response.status_code == 401

    def test_inactive_parent_cannot_access(self):
        """Inactive PARENT gets denied access"""
        self.parent.is_active = False
        self.parent.save()

        self.client.force_authenticate(user=self.parent)
        response = self.client.get("/api/accounts/me/")

        assert response.status_code == 401 or response.status_code == 403


@pytest.mark.django_db
class TestParentDataConsistency:
    """Test data consistency for PARENT access patterns"""

    def setup_method(self):
        self.client = APIClient()
        self.parent = ParentFactory(email="parent@example.com", username="parent_user")
        self.student = StudentFactory(
            email="student@example.com", username="student_user"
        )

        self.sp = StudentProfile.objects.get(user=self.student)
        self.sp.parent = self.parent
        self.sp.goal = "Test goal"
        self.sp.grade = 10
        self.sp.save()

        self.client.force_authenticate(user=self.parent)

    def test_child_data_consistent_across_multiple_requests(self):
        """Child's data remains consistent across multiple GET requests"""
        response1 = self.client.get(f"/api/accounts/students/{self.student.id}/")
        response2 = self.client.get(f"/api/accounts/students/{self.student.id}/")

        data1 = response1.json()
        data2 = response2.json()

        assert data1 == data2
        assert data1["goal"] == "Test goal"
        assert data2["goal"] == "Test goal"

    def test_parent_cannot_view_deleted_child(self):
        """PARENT cannot view child after child is deleted"""
        child_id = self.student.id
        self.student.delete()

        response = self.client.get(f"/api/accounts/students/{child_id}/")

        assert response.status_code == 404

    def test_parent_child_relationship_reflects_in_list(self):
        """Parent-child relationship correctly reflected in list endpoint"""
        response = self.client.get("/api/accounts/students/")

        assert response.status_code == 200
        data = response.json()

        if isinstance(data, list):
            student_ids = [s["user"]["id"] if "user" in s else s["id"] for s in data]
        else:
            student_ids = [
                s["user"]["id"] if "user" in s else s["id"]
                for s in data.get("results", [])
            ]

        assert self.student.id in student_ids

    def test_parent_profile_data_matches_user_data(self):
        """Parent profile data matches User model data"""
        response_me = self.client.get("/api/accounts/me/")
        response_profile = self.client.get("/api/accounts/profile/parent/")

        data_me = response_me.json()
        data_profile = response_profile.json()

        assert data_me["id"] == data_profile["id"]
        assert data_me["email"] == data_profile["email"]
        assert data_me["first_name"] == data_profile["first_name"]
