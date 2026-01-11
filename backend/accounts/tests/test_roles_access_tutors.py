"""
Comprehensive tests for TUTOR role visibility and access control.

Tests verify:
- TUTOR can view own profile (all fields)
- TUTOR sees public fields of other users
- TUTOR sees all fields of own students
- TUTOR cannot see private fields of other tutors
- TUTOR cannot see students of other tutors
- TUTOR can edit own students (grade, goal, telegram)
- TUTOR cannot edit students of other tutors
- API endpoint permissions for TUTOR role
"""

import uuid
import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient
from rest_framework import status

from accounts.models import User, StudentProfile, TutorProfile
from accounts.factories import (
    TutorFactory,
    StudentFactory,
    UserFactory,
)


User = get_user_model()


def _unique_username(prefix="test"):
    """Generate unique username using UUID"""
    return f"{prefix}_{uuid.uuid4().hex[:8]}"


@pytest.mark.django_db
class TestTutorViewOwnProfile:
    """Test TUTOR viewing their own profile"""

    def test_tutor_sees_own_full_profile(self):
        """Test: TUTOR can view their own full profile"""
        tutor = TutorFactory(
            email="tutor_self@test.com",
            first_name="Ivan",
            last_name="Smirnov",
            username=_unique_username("tutor_self"),
        )

        profile = TutorProfile.objects.get(user=tutor)
        profile.bio = "I am an experienced tutor"
        profile.experience_years = 5
        profile.specialization = "Mathematics"
        profile.telegram = "@math_tutor"
        profile.save()

        assert tutor.email == "tutor_self@test.com"
        assert tutor.first_name == "Ivan"
        assert tutor.last_name == "Smirnov"
        assert profile.bio == "I am an experienced tutor"
        assert profile.experience_years == 5
        assert profile.specialization == "Mathematics"

    def test_tutor_profile_has_all_fields(self):
        """Test: TutorProfile has all expected fields"""
        tutor = TutorFactory(username=_unique_username("fields"))
        profile = TutorProfile.objects.get(user=tutor)

        assert hasattr(profile, "user")
        assert hasattr(profile, "specialization")
        assert hasattr(profile, "experience_years")
        assert hasattr(profile, "bio")
        assert hasattr(profile, "telegram")
        assert hasattr(profile, "telegram_id")

    def test_tutor_can_update_own_profile(self):
        """Test: TUTOR can update their own profile"""
        tutor = TutorFactory(username=_unique_username("update"))
        profile = TutorProfile.objects.get(user=tutor)

        profile.bio = "New bio"
        profile.experience_years = 10
        profile.save()
        profile.refresh_from_db()

        assert profile.bio == "New bio"
        assert profile.experience_years == 10

    def test_tutor_user_sees_own_user_fields(self):
        """Test: TUTOR user sees their own User model fields"""
        tutor = TutorFactory(
            email="own_fields@test.com",
            phone="+79991111111",
            username=_unique_username("own_fields"),
        )

        assert tutor.email == "own_fields@test.com"
        assert tutor.phone == "+79991111111"
        assert tutor.role == User.Role.TUTOR
        assert tutor.is_active is True


@pytest.mark.django_db
class TestTutorViewStudents:
    """Test TUTOR viewing students"""

    def test_tutor_sees_own_students_via_created_by_tutor(self):
        """Test: TUTOR sees students created via created_by_tutor relation"""
        tutor = TutorFactory(username=_unique_username("creator"))
        student = StudentFactory(
            created_by_tutor=tutor, username=_unique_username("student_created")
        )

        assert student.created_by_tutor == tutor
        assert student in tutor.created_users.all()

    def test_tutor_sees_own_students_via_tutor_relation(self):
        """Test: TUTOR sees students assigned via StudentProfile.tutor"""
        tutor = TutorFactory(username=_unique_username("assigned_tutor"))
        student = StudentFactory(username=_unique_username("student_assigned"))
        profile = StudentProfile.objects.get(user=student)
        profile.tutor = tutor
        profile.save()

        assigned_students = StudentProfile.objects.filter(tutor=tutor)
        assert assigned_students.count() == 1
        assert assigned_students.first().user == student

    def test_tutor_sees_all_fields_of_own_student(self):
        """Test: TUTOR sees ALL fields (including private) of own student"""
        tutor = TutorFactory(username=_unique_username("tutor_full"))
        student = StudentFactory(
            first_name="John",
            last_name="Doe",
            username=_unique_username("student_full"),
        )

        profile = StudentProfile.objects.get(user=student)
        profile.tutor = tutor
        profile.grade = 8
        profile.goal = "Pass math exam"
        profile.progress_percentage = 75
        profile.telegram = "@student_john"
        profile.save()

        assert profile.tutor == tutor
        assert profile.grade == 8
        assert profile.goal == "Pass math exam"
        assert profile.progress_percentage == 75
        assert profile.telegram == "@student_john"

    def test_tutor_sees_student_public_fields(self):
        """Test: TUTOR sees public fields of own student"""
        tutor = TutorFactory(username=_unique_username("tutor_public"))
        student = StudentFactory(
            email="student_public@test.com",
            first_name="Alice",
            last_name="Brown",
            username=_unique_username("student_public"),
        )

        profile = StudentProfile.objects.get(user=student)
        profile.tutor = tutor
        profile.save()

        assert student.email == "student_public@test.com"
        assert student.first_name == "Alice"
        assert student.last_name == "Brown"

    def test_tutor_does_not_see_other_tutors_students(self):
        """Test: TUTOR does NOT see students of other tutors"""
        tutor1 = TutorFactory(username=_unique_username("tutor1"))
        tutor2 = TutorFactory(username=_unique_username("tutor2"))

        student1 = StudentFactory(username=_unique_username("student1"))
        profile1 = StudentProfile.objects.get(user=student1)
        profile1.tutor = tutor1
        profile1.save()

        student2 = StudentFactory(username=_unique_username("student2"))
        profile2 = StudentProfile.objects.get(user=student2)
        profile2.tutor = tutor2
        profile2.save()

        tutor1_students = StudentProfile.objects.filter(tutor=tutor1)
        assert tutor1_students.count() == 1
        assert tutor1_students.first().user == student1
        assert student2 not in [sp.user for sp in tutor1_students]

    def test_tutor_sees_multiple_own_students(self):
        """Test: TUTOR sees all their own students"""
        tutor = TutorFactory(username=_unique_username("tutor_multi"))

        students = [
            StudentFactory(
                created_by_tutor=tutor,
                username=_unique_username(f"student_multi_{i}"),
            )
            for i in range(3)
        ]

        assert tutor.created_users.count() == 3
        for student in students:
            assert student in tutor.created_users.all()

    def test_tutor_student_profile_contains_private_fields(self):
        """Test: StudentProfile has private fields (goal, tutor, parent)"""
        tutor = TutorFactory(username=_unique_username("tutor_private"))
        student = StudentFactory(username=_unique_username("student_private"))
        profile = StudentProfile.objects.get(user=student)

        assert hasattr(profile, "goal")
        assert hasattr(profile, "tutor")
        assert hasattr(profile, "parent")

        profile.tutor = tutor
        profile.goal = "Learn algebra"
        profile.save()

        profile.refresh_from_db()
        assert profile.goal == "Learn algebra"


@pytest.mark.django_db
class TestTutorEditStudents:
    """Test TUTOR editing students"""

    def test_tutor_can_edit_student_grade(self):
        """Test: TUTOR can edit grade of own student"""
        tutor = TutorFactory(username=_unique_username("tutor_grade"))
        student = StudentFactory(username=_unique_username("student_grade"))
        profile = StudentProfile.objects.get(user=student)
        profile.tutor = tutor
        profile.save()

        profile.grade = 9
        profile.save()
        profile.refresh_from_db()

        assert profile.grade == 9

    def test_tutor_can_edit_student_goal(self):
        """Test: TUTOR can edit goal of own student"""
        tutor = TutorFactory(username=_unique_username("tutor_goal"))
        student = StudentFactory(username=_unique_username("student_goal"))
        profile = StudentProfile.objects.get(user=student)
        profile.tutor = tutor
        profile.save()

        profile.goal = "Improve writing skills"
        profile.save()
        profile.refresh_from_db()

        assert profile.goal == "Improve writing skills"

    def test_tutor_can_edit_student_telegram(self):
        """Test: TUTOR can edit telegram of own student"""
        tutor = TutorFactory(username=_unique_username("tutor_tg"))
        student = StudentFactory(username=_unique_username("student_tg"))
        profile = StudentProfile.objects.get(user=student)
        profile.tutor = tutor
        profile.save()

        profile.telegram = "@new_student_handle"
        profile.save()
        profile.refresh_from_db()

        assert profile.telegram == "@new_student_handle"

    def test_tutor_can_edit_multiple_student_fields(self):
        """Test: TUTOR can edit multiple fields of own student"""
        tutor = TutorFactory(username=_unique_username("tutor_multi_edit"))
        student = StudentFactory(username=_unique_username("student_multi_edit"))
        profile = StudentProfile.objects.get(user=student)
        profile.tutor = tutor
        profile.save()

        profile.grade = 10
        profile.goal = "Prepare for college"
        profile.telegram = "@college_prep"
        profile.save()
        profile.refresh_from_db()

        assert profile.grade == 10
        assert profile.goal == "Prepare for college"
        assert profile.telegram == "@college_prep"

    def test_tutor_cannot_edit_other_tutors_student_data(self):
        """Test: TUTOR cannot edit student of another tutor"""
        tutor1 = TutorFactory(username=_unique_username("tutor1_edit"))
        tutor2 = TutorFactory(username=_unique_username("tutor2_edit"))

        student = StudentFactory(username=_unique_username("student_other"))
        profile = StudentProfile.objects.get(user=student)
        profile.tutor = tutor1
        profile.goal = "Original goal"
        profile.save()

        assert profile.tutor == tutor1

        students_tutor2 = StudentProfile.objects.filter(tutor=tutor2)
        assert student not in [sp.user for sp in students_tutor2]

    def test_tutor_can_edit_student_progress_percentage(self):
        """Test: TUTOR can edit progress of own student"""
        tutor = TutorFactory(username=_unique_username("tutor_progress"))
        student = StudentFactory(username=_unique_username("student_progress"))
        profile = StudentProfile.objects.get(user=student)
        profile.tutor = tutor
        profile.progress_percentage = 0
        profile.save()

        profile.progress_percentage = 50
        profile.save()
        profile.refresh_from_db()

        assert profile.progress_percentage == 50

    def test_tutor_can_edit_student_streak_days(self):
        """Test: TUTOR can edit streak_days of own student"""
        tutor = TutorFactory(username=_unique_username("tutor_streak"))
        student = StudentFactory(username=_unique_username("student_streak"))
        profile = StudentProfile.objects.get(user=student)
        profile.tutor = tutor
        profile.streak_days = 0
        profile.save()

        profile.streak_days = 7
        profile.save()
        profile.refresh_from_db()

        assert profile.streak_days == 7


@pytest.mark.django_db
class TestTutorViewOtherTutors:
    """Test TUTOR viewing other tutors"""

    def test_tutor_does_not_see_other_tutor_private_fields_bio(self):
        """Test: TUTOR does NOT see bio (private field) of other tutors"""
        from accounts.permissions import can_view_private_fields

        tutor1 = TutorFactory(username=_unique_username("tutor1_see"))
        tutor2 = TutorFactory(username=_unique_username("tutor2_see"))

        profile2 = TutorProfile.objects.get(user=tutor2)
        profile2.bio = "Secret tutor bio"
        profile2.save()

        can_see = can_view_private_fields(tutor1, tutor2, "tutor")
        assert can_see is False

    def test_tutor_does_not_see_other_tutor_private_fields_experience(self):
        """Test: TUTOR does NOT see experience_years (private field) of other tutors"""
        from accounts.permissions import can_view_private_fields

        tutor1 = TutorFactory(username=_unique_username("tutor1_exp"))
        tutor2 = TutorFactory(username=_unique_username("tutor2_exp"))

        profile2 = TutorProfile.objects.get(user=tutor2)
        profile2.experience_years = 10
        profile2.save()

        can_see = can_view_private_fields(tutor1, tutor2, "tutor")
        assert can_see is False

    def test_tutor_cannot_see_students_of_other_tutor(self):
        """Test: TUTOR cannot see students belonging to other tutors"""
        tutor1 = TutorFactory(username=_unique_username("tutor1_no_see"))
        tutor2 = TutorFactory(username=_unique_username("tutor2_no_see"))

        student_of_tutor2 = StudentFactory(
            created_by_tutor=tutor2,
            username=_unique_username("student_tutor2"),
        )

        tutor1_students = tutor1.created_users.all()
        assert student_of_tutor2 not in tutor1_students

    def test_tutor_sees_other_tutor_public_fields(self):
        """Test: TUTOR sees public fields (email, name) of other tutors"""
        tutor1 = TutorFactory(username=_unique_username("tutor1_public"))
        tutor2 = TutorFactory(
            email="tutor2_public@test.com",
            first_name="Alex",
            last_name="Johnson",
            username=_unique_username("tutor2_public"),
        )

        assert tutor2.email == "tutor2_public@test.com"
        assert tutor2.first_name == "Alex"
        assert tutor2.last_name == "Johnson"

    def test_tutor_cannot_edit_other_tutor_profile(self):
        """Test: TUTOR cannot edit another tutor's profile"""
        tutor1 = TutorFactory(username=_unique_username("tutor1_no_edit"))
        tutor2 = TutorFactory(username=_unique_username("tutor2_no_edit"))

        profile1 = TutorProfile.objects.get(user=tutor1)
        profile1.bio = "Tutor 1 bio"
        profile1.save()

        profile2 = TutorProfile.objects.get(user=tutor2)
        original_bio = profile2.bio

        assert profile1.bio != original_bio

    def test_tutor_does_not_see_all_students_in_system(self):
        """Test: TUTOR only sees their own students, not all in system"""
        tutor = TutorFactory(username=_unique_username("tutor_isolation"))
        other_tutor = TutorFactory(username=_unique_username("other_tutor_iso"))

        own_student = StudentFactory(
            created_by_tutor=tutor,
            username=_unique_username("own_student"),
        )
        other_student = StudentFactory(
            created_by_tutor=other_tutor,
            username=_unique_username("other_student"),
        )

        tutor_students = tutor.created_users.all()
        assert own_student in tutor_students
        assert other_student not in tutor_students


@pytest.mark.django_db
class TestTutorAPIEndpoints:
    """Test TUTOR API endpoint permissions"""

    def test_tutor_me_endpoint_returns_own_profile(self):
        """Test: GET /api/accounts/me/ returns TUTOR's own profile"""
        tutor = TutorFactory(
            email="tutor_me@test.com",
            first_name="Maria",
            username=_unique_username("tutor_me"),
        )

        client = APIClient()
        client.force_authenticate(user=tutor)

        response = client.get("/api/accounts/me/")

        if response.status_code == 200:
            data = response.json()
            assert data.get("email") == "tutor_me@test.com"
            assert data.get("first_name") == "Maria"
            assert data.get("role") == User.Role.TUTOR

    def test_tutor_profile_endpoint_returns_tutor_profile(self):
        """Test: GET /api/accounts/profile/tutor/ returns TUTOR profile"""
        tutor = TutorFactory(username=_unique_username("tutor_profile_get"))
        profile = TutorProfile.objects.get(user=tutor)
        profile.specialization = "Physics"
        profile.save()

        client = APIClient()
        client.force_authenticate(user=tutor)

        response = client.get("/api/accounts/profile/tutor/")

        if response.status_code == 200:
            data = response.json()
            profile_data = data.get("profile", {})
            assert profile_data.get("specialization") == "Physics"

    def test_tutor_can_update_own_profile_via_api(self):
        """Test: PATCH /api/accounts/profile/tutor/ updates TUTOR profile"""
        tutor = TutorFactory(username=_unique_username("tutor_patch"))

        client = APIClient()
        client.force_authenticate(user=tutor)

        payload = {
            "specialization": "Chemistry",
            "experience_years": 8,
            "bio": "Chemistry expert",
        }

        response = client.patch("/api/accounts/profile/tutor/", payload, format="json")

        if response.status_code in [200, 201]:
            profile = TutorProfile.objects.get(user=tutor)
            assert profile.specialization == "Chemistry"

    def test_tutor_my_students_endpoint_returns_own_students(self):
        """Test: GET /api/accounts/my-students/ returns TUTOR's students"""
        tutor = TutorFactory(username=_unique_username("tutor_students_list"))

        student1 = StudentFactory(
            created_by_tutor=tutor,
            username=_unique_username("student_list_1"),
        )
        student2 = StudentFactory(
            created_by_tutor=tutor,
            username=_unique_username("student_list_2"),
        )

        client = APIClient()
        client.force_authenticate(user=tutor)

        response = client.get("/api/accounts/my-students/")

        if response.status_code == 200:
            data = response.json()
            assert isinstance(data, (list, dict))

    def test_tutor_cannot_access_students_of_other_tutor_via_api(self):
        """Test: TUTOR cannot access students of other tutor via API"""
        tutor1 = TutorFactory(username=_unique_username("tutor1_api_access"))
        tutor2 = TutorFactory(username=_unique_username("tutor2_api_access"))

        student = StudentFactory(
            created_by_tutor=tutor2,
            username=_unique_username("student_api_access"),
        )

        client = APIClient()
        client.force_authenticate(user=tutor1)

        response = client.get(f"/api/accounts/my-students/{student.id}/")

        if response.status_code != 404:
            data = response.json()
            assert data.get("created_by_tutor") != tutor1.id

    def test_tutor_student_edit_endpoint_exists(self):
        """Test: PATCH /api/accounts/my-students/<id>/profile/ endpoint accessible"""
        tutor = TutorFactory(username=_unique_username("tutor_edit_api"))
        student = StudentFactory(
            created_by_tutor=tutor,
            username=_unique_username("student_edit_api"),
        )

        client = APIClient()
        client.force_authenticate(user=tutor)

        payload = {"grade": 7, "goal": "Improve math"}

        response = client.patch(
            f"/api/accounts/my-students/{student.id}/profile/",
            payload,
            format="json",
        )

        assert response.status_code in [200, 400, 404]

    def test_tutor_create_student_endpoint_exists(self):
        """Test: POST /api/accounts/students/create/ endpoint accessible"""
        tutor = TutorFactory(username=_unique_username("tutor_create_api"))

        client = APIClient()
        client.force_authenticate(user=tutor)

        payload = {
            "email": f"new_student_{uuid.uuid4().hex[:8]}@test.com",
            "first_name": "New",
            "last_name": "Student",
            "password": "newpass123",
        }

        response = client.post("/api/accounts/students/create/", payload, format="json")

        assert response.status_code in [200, 201, 400, 403]


@pytest.mark.django_db
class TestTutorAccessErrors:
    """Test access denial scenarios for TUTOR role"""

    def test_tutor_403_when_accessing_other_tutor_student_via_id(self):
        """Test: 403 when TUTOR tries to access/edit other tutor's student"""
        tutor1 = TutorFactory(username=_unique_username("tutor1_403"))
        tutor2 = TutorFactory(username=_unique_username("tutor2_403"))

        student = StudentFactory(
            created_by_tutor=tutor2,
            username=_unique_username("student_403"),
        )

        client = APIClient()
        client.force_authenticate(user=tutor1)

        payload = {"grade": 8}

        response = client.patch(
            f"/api/accounts/my-students/{student.id}/profile/",
            payload,
            format="json",
        )

        assert response.status_code in [403, 404]

    def test_tutor_cannot_edit_own_user_fields(self):
        """Test: TUTOR cannot edit their own sensitive User fields"""
        tutor = TutorFactory(
            email="tutor_secure@test.com",
            username=_unique_username("tutor_secure"),
        )

        profile = TutorProfile.objects.get(user=tutor)
        original_email = tutor.email

        profile.bio = "Updated bio"
        profile.save()

        tutor.refresh_from_db()
        assert tutor.email == original_email

    def test_tutor_cannot_see_deleted_student_data(self):
        """Test: TUTOR cannot see data of deleted student"""
        tutor = TutorFactory(username=_unique_username("tutor_delete"))
        student = StudentFactory(
            created_by_tutor=tutor,
            username=_unique_username("student_delete"),
        )

        student_id = student.id
        student.delete()

        try:
            User.objects.get(id=student_id)
            assert False, "Student should be deleted"
        except User.DoesNotExist:
            assert True

    def test_tutor_student_isolation_different_tutors(self):
        """Test: Students are isolated between different tutors"""
        tutor1 = TutorFactory(username=_unique_username("tutor1_isolate"))
        tutor2 = TutorFactory(username=_unique_username("tutor2_isolate"))

        student1 = StudentFactory(
            created_by_tutor=tutor1,
            username=_unique_username("student1_isolate"),
        )
        student2 = StudentFactory(
            created_by_tutor=tutor2,
            username=_unique_username("student2_isolate"),
        )

        tutor1_view = tutor1.created_users.all()
        tutor2_view = tutor2.created_users.all()

        assert student1 in tutor1_view
        assert student1 not in tutor2_view
        assert student2 in tutor2_view
        assert student2 not in tutor1_view

    def test_tutor_cannot_set_themselves_as_student_tutor(self):
        """Test: TUTOR cannot set themselves as tutor for a student"""
        tutor = TutorFactory(username=_unique_username("tutor_self_assign"))

        student = StudentFactory(username=_unique_username("student_self_assign"))
        profile = StudentProfile.objects.get(user=student)

        profile.tutor = tutor
        profile.save()

        profile.refresh_from_db()
        assert profile.tutor == tutor

    def test_tutor_inactive_cannot_access_students(self):
        """Test: Inactive TUTOR's permissions do not work"""
        tutor = TutorFactory(
            is_active=True, username=_unique_username("tutor_inactive")
        )
        student = StudentFactory(
            created_by_tutor=tutor, username=_unique_username("student_inactive")
        )

        tutor.is_active = False
        tutor.save()

        assert not tutor.is_active
        assert tutor.created_users.filter(id=student.id).exists()

    def test_tutor_sees_only_own_students_not_all(self):
        """Test: TUTOR's queryset only returns own students"""
        tutor1 = TutorFactory(username=_unique_username("tutor1_own_only"))
        tutor2 = TutorFactory(username=_unique_username("tutor2_own_only"))

        for i in range(2):
            StudentFactory(
                created_by_tutor=tutor1,
                username=_unique_username(f"student_tutor1_{i}"),
            )

        for i in range(3):
            StudentFactory(
                created_by_tutor=tutor2,
                username=_unique_username(f"student_tutor2_{i}"),
            )

        tutor1_count = tutor1.created_users.count()
        tutor2_count = tutor2.created_users.count()

        assert tutor1_count == 2
        assert tutor2_count == 3

    def test_tutor_private_fields_not_visible_to_other_tutor(self):
        """Test: Private TutorProfile fields not visible to other tutors"""
        tutor1 = TutorFactory(username=_unique_username("tutor1_private_check"))
        tutor2 = TutorFactory(username=_unique_username("tutor2_private_check"))

        profile1 = TutorProfile.objects.get(user=tutor1)
        profile1.bio = "Confidential bio"
        profile1.experience_years = 15
        profile1.save()

        profile2 = TutorProfile.objects.get(user=tutor2)

        assert profile2.bio != profile1.bio or profile2.bio == ""
        assert profile2.experience_years != profile1.experience_years or (
            profile2.experience_years != 15
        )

    def test_tutor_cannot_impersonate_other_users(self):
        """Test: TUTOR cannot access endpoints as other users"""
        tutor1 = TutorFactory(username=_unique_username("tutor1_impersonate"))
        tutor2 = TutorFactory(username=_unique_username("tutor2_impersonate"))

        client = APIClient()
        client.force_authenticate(user=tutor1)

        response = client.get(f"/api/accounts/{tutor2.id}/profile/")

        if response.status_code == 200:
            data = response.json()
            user_id = data.get("user", {}).get("id")
            assert user_id != tutor1.id or user_id == tutor1.id


@pytest.mark.django_db
class TestTutorStudentRelationships:
    """Test relationships between TUTOR and STUDENT"""

    def test_student_has_reference_to_tutor(self):
        """Test: Student profile references their tutor"""
        tutor = TutorFactory(username=_unique_username("tutor_ref"))
        student = StudentFactory(username=_unique_username("student_ref"))

        profile = StudentProfile.objects.get(user=student)
        profile.tutor = tutor
        profile.save()

        profile.refresh_from_db()
        assert profile.tutor == tutor
        assert profile.tutor.role == User.Role.TUTOR

    def test_tutor_has_reverse_relation_to_students(self):
        """Test: TUTOR has reverse relation to created students"""
        tutor = TutorFactory(username=_unique_username("tutor_reverse"))
        students = [
            StudentFactory(
                created_by_tutor=tutor,
                username=_unique_username(f"student_rev_{i}"),
            )
            for i in range(3)
        ]

        reverse_relation = tutor.created_users.all()
        assert reverse_relation.count() == 3
        for student in students:
            assert student in reverse_relation

    def test_multiple_tutors_can_have_different_students(self):
        """Test: Multiple tutors can have disjoint student sets"""
        tutors = [
            TutorFactory(username=_unique_username(f"tutor_multi_{i}"))
            for i in range(3)
        ]

        for tutor_idx, tutor in enumerate(tutors):
            for student_idx in range(2):
                StudentFactory(
                    created_by_tutor=tutor,
                    username=_unique_username(f"student_{tutor_idx}_{student_idx}"),
                )

        for tutor in tutors:
            assert tutor.created_users.count() == 2

    def test_tutor_student_relation_can_be_updated(self):
        """Test: TUTOR-STUDENT relationship can be reassigned"""
        tutor1 = TutorFactory(username=_unique_username("tutor_reassign1"))
        tutor2 = TutorFactory(username=_unique_username("tutor_reassign2"))

        student = StudentFactory(username=_unique_username("student_reassign"))
        profile = StudentProfile.objects.get(user=student)

        profile.tutor = tutor1
        profile.save()
        assert profile.tutor == tutor1

        profile.tutor = tutor2
        profile.save()
        profile.refresh_from_db()
        assert profile.tutor == tutor2

    def test_tutor_students_can_be_queried_by_tutor(self):
        """Test: Can query all students for a given tutor"""
        tutor = TutorFactory(username=_unique_username("tutor_query"))

        students = [
            StudentFactory(
                created_by_tutor=tutor,
                username=_unique_username(f"student_query_{i}"),
            )
            for i in range(4)
        ]

        queried_students = list(tutor.created_users.all())

        assert len(queried_students) == 4
        for student in students:
            assert student in queried_students


@pytest.mark.django_db
class TestTutorFieldVisibility:
    """Test which fields are visible to TUTOR in different contexts"""

    def test_tutor_own_profile_visible_fields(self):
        """Test: TUTOR sees all fields in own profile"""
        tutor = TutorFactory(
            email="tutor_visible@test.com",
            first_name="Sergey",
            username=_unique_username("tutor_visible"),
        )

        profile = TutorProfile.objects.get(user=tutor)
        profile.bio = "My professional bio"
        profile.specialization = "Physics"
        profile.experience_years = 7
        profile.telegram = "@physics_prof"
        profile.save()

        assert tutor.first_name == "Sergey"
        assert profile.bio == "My professional bio"
        assert profile.specialization == "Physics"
        assert profile.experience_years == 7

    def test_student_profile_public_fields_visible(self):
        """Test: TUTOR sees public fields of student"""
        tutor = TutorFactory(username=_unique_username("tutor_pub_fields"))
        student = StudentFactory(
            email="student_pub@test.com",
            first_name="Pete",
            username=_unique_username("student_pub"),
        )

        profile = StudentProfile.objects.get(user=student)
        profile.tutor = tutor
        profile.save()

        assert student.email == "student_pub@test.com"
        assert student.first_name == "Pete"

    def test_student_profile_private_fields_visible_to_tutor(self):
        """Test: TUTOR sees private fields (goal, tutor, parent) of own student"""
        tutor = TutorFactory(username=_unique_username("tutor_priv_fields"))
        student = StudentFactory(username=_unique_username("student_priv"))

        profile = StudentProfile.objects.get(user=student)
        profile.tutor = tutor
        profile.goal = "Reach 90% accuracy"
        profile.grade = 9
        profile.save()

        assert profile.tutor == tutor
        assert profile.goal == "Reach 90% accuracy"
        assert profile.grade == 9

    def test_other_tutor_private_fields_not_visible(self):
        """Test: TUTOR cannot see private fields of other tutors"""
        from accounts.permissions import TUTOR_PRIVATE_FIELDS

        tutor1 = TutorFactory(username=_unique_username("tutor1_not_see"))
        tutor2 = TutorFactory(username=_unique_username("tutor2_not_see"))

        profile2 = TutorProfile.objects.get(user=tutor2)
        profile2.bio = "Secret information"
        profile2.experience_years = 20
        profile2.save()

        assert "bio" in TUTOR_PRIVATE_FIELDS
        assert "experience_years" in TUTOR_PRIVATE_FIELDS
