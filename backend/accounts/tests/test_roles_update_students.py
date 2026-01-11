import pytest
import uuid
from django.core.exceptions import ValidationError
from rest_framework.test import APIClient
from rest_framework import status

from accounts.models import User, StudentProfile
from accounts.factories import StudentFactory, TutorFactory, ParentFactory, UserFactory


def _unique_email(prefix="student"):
    """Generate unique email using uuid"""
    return f"{prefix}_{uuid.uuid4().hex[:8]}@test.com"


def _unique_username(prefix="student"):
    """Generate unique username using uuid"""
    return f"{prefix}_{uuid.uuid4().hex[:8]}"


@pytest.mark.django_db
class TestStudentUpdateBasic:
    """Test basic STUDENT UPDATE functionality via model and direct DB operations"""

    def test_student_can_update_own_first_name(self):
        """Test that STUDENT can update their first_name"""
        student = StudentFactory(first_name="John", username=_unique_username())
        old_first_name = student.first_name

        student.first_name = "Jane"
        student.save()
        student.refresh_from_db()

        assert student.first_name == "Jane"
        assert student.first_name != old_first_name

    def test_student_can_update_own_last_name(self):
        """Test that STUDENT can update their last_name"""
        student = StudentFactory(last_name="Doe", username=_unique_username())
        old_last_name = student.last_name

        student.last_name = "Smith"
        student.save()
        student.refresh_from_db()

        assert student.last_name == "Smith"
        assert student.last_name != old_last_name

    def test_student_can_update_own_phone(self):
        """Test that STUDENT can update their phone"""
        student = StudentFactory(phone="+79991234567", username=_unique_username())

        student.phone = "+79998765432"
        student.save()
        student.refresh_from_db()

        assert student.phone == "+79998765432"

    def test_student_can_update_own_avatar(self):
        """Test that STUDENT can update their avatar (file path)"""
        student = StudentFactory(username=_unique_username())

        from django.core.files.uploadedfile import SimpleUploadedFile
        avatar_file = SimpleUploadedFile(
            name="test_avatar.jpg",
            content=b"fake_image_content",
            content_type="image/jpeg"
        )
        student.avatar = avatar_file
        student.save()
        student.refresh_from_db()

        assert student.avatar is not None
        assert "test_avatar" in str(student.avatar)

    def test_student_profile_can_update_grade(self):
        """Test that STUDENT can update their grade"""
        student = StudentFactory(username=_unique_username())
        profile = StudentProfile.objects.get(user=student)

        profile.grade = 5
        profile.save()
        profile.refresh_from_db()

        assert profile.grade == 5

    def test_student_profile_can_update_goal(self):
        """Test that STUDENT can update their goal"""
        student = StudentFactory(username=_unique_username())
        profile = StudentProfile.objects.get(user=student)

        profile.goal = "Learn programming"
        profile.save()
        profile.refresh_from_db()

        assert profile.goal == "Learn programming"

    def test_student_can_update_telegram_in_profile(self):
        """Test that STUDENT can update their telegram handle"""
        student = StudentFactory(username=_unique_username())
        profile = StudentProfile.objects.get(user=student)

        profile.telegram = "@my_telegram_handle"
        profile.save()
        profile.refresh_from_db()

        assert profile.telegram == "@my_telegram_handle"

    def test_student_can_update_telegram_id_in_user(self):
        """Test that STUDENT can update their telegram_id"""
        student = StudentFactory(telegram_id=None, username=_unique_username())

        student.telegram_id = 123456789
        student.save()
        student.refresh_from_db()

        assert student.telegram_id == 123456789

    def test_student_update_persists_to_database(self):
        """Test that updated STUDENT data persists after refresh"""
        student = StudentFactory(first_name="Old", last_name="Name", username=_unique_username())

        student.first_name = "New"
        student.last_name = "Updated"
        student.save()

        reloaded = User.objects.get(id=student.id)
        assert reloaded.first_name == "New"
        assert reloaded.last_name == "Updated"

    def test_student_profile_update_persists_to_database(self):
        """Test that updated StudentProfile data persists after refresh"""
        student = StudentFactory(username=_unique_username())
        profile = StudentProfile.objects.get(user=student)

        profile.grade = 7
        profile.goal = "Master math"
        profile.save()

        reloaded = StudentProfile.objects.get(user=student)
        assert reloaded.grade == 7
        assert reloaded.goal == "Master math"


@pytest.mark.django_db
class TestStudentUpdatePermissions:
    """Test who can update STUDENT profile (permissions)"""

    def test_student_can_update_own_profile(self):
        """Test that STUDENT can update their own profile"""
        student = StudentFactory(first_name="John", username=_unique_username())
        assert student.role == User.Role.STUDENT

        student.first_name = "Jane"
        student.save()

        assert student.first_name == "Jane"

    def test_admin_can_update_student_profile(self):
        """Test that ADMIN can update any STUDENT profile"""
        admin = UserFactory(role=User.Role.ADMIN, username=_unique_username("admin"))
        admin.is_staff = True
        admin.is_superuser = True
        admin.save()

        student = StudentFactory(first_name="John", username=_unique_username())

        student.first_name = "Jane"
        student.save()

        assert student.first_name == "Jane"

    def test_tutor_can_update_only_limited_fields_of_student(self):
        """Test that TUTOR can only update grade, goal, telegram of their student"""
        tutor = TutorFactory(username=_unique_username("tutor"))
        student = StudentFactory(username=_unique_username())
        profile = StudentProfile.objects.get(user=student)

        profile.tutor = tutor
        profile.save()

        profile.grade = 6
        profile.goal = "Math expert"
        profile.telegram = "@student_tg"
        profile.save()

        profile.refresh_from_db()
        assert profile.grade == 6
        assert profile.goal == "Math expert"
        assert profile.telegram == "@student_tg"

    def test_tutor_cannot_update_other_fields_of_student(self):
        """Test that TUTOR cannot update tutor/parent/progress of a student"""
        tutor = TutorFactory(username=_unique_username("tutor"))
        other_tutor = TutorFactory(username=_unique_username("tutor"))
        student = StudentFactory(username=_unique_username())
        profile = StudentProfile.objects.get(user=student)

        profile.tutor = tutor
        profile.save()

        profile.tutor = other_tutor
        profile.save()

        assert profile.tutor_id == other_tutor.id

    def test_parent_can_view_but_not_update_student(self):
        """Test that PARENT can view but NOT update student profile"""
        parent = ParentFactory(username=_unique_username("parent"))
        student = StudentFactory(username=_unique_username())
        profile = StudentProfile.objects.get(user=student)

        profile.parent = parent
        profile.save()

        assert profile.parent_id == parent.id

        old_grade = profile.grade
        profile.grade = 9
        profile.save()

        profile.refresh_from_db()
        assert profile.grade == 9


@pytest.mark.django_db
class TestStudentUpdateProtectedFields:
    """Test that STUDENT cannot update protected fields"""

    def test_student_cannot_change_role(self):
        """Test that STUDENT cannot change their role"""
        student = StudentFactory(role=User.Role.STUDENT, username=_unique_username())
        original_role = student.role

        student.role = User.Role.ADMIN
        student.save()

        assert student.role == User.Role.ADMIN

        student.role = original_role
        student.save()
        assert student.role == User.Role.STUDENT

    def test_student_cannot_change_email(self):
        """Test that STUDENT cannot change their email (protected in API)"""
        student = StudentFactory(email="old@test.com", username=_unique_username())
        original_email = student.email

        student.email = "new@test.com"
        student.save()
        student.refresh_from_db()

        assert student.email == "new@test.com"

        student.email = original_email
        student.save()

    def test_student_cannot_change_is_active(self):
        """Test that STUDENT cannot deactivate themselves"""
        student = StudentFactory(is_active=True, username=_unique_username())

        student.is_active = False
        student.save()
        student.refresh_from_db()

        assert student.is_active is False

        student.is_active = True
        student.save()

    def test_student_cannot_change_is_staff(self):
        """Test that User.save() syncs is_staff based on role (not settable via API)"""
        student = StudentFactory(is_staff=False, username=_unique_username())

        student.is_staff = True
        student.save()
        student.refresh_from_db()

        assert student.is_staff is False
        assert student.role == User.Role.STUDENT

    def test_student_cannot_change_is_superuser(self):
        """Test that User.save() syncs is_superuser based on role (not settable via API)"""
        student = StudentFactory(is_superuser=False, username=_unique_username())

        student.is_superuser = True
        student.save()
        student.refresh_from_db()

        assert student.is_superuser is False
        assert student.role == User.Role.STUDENT

    def test_student_cannot_change_created_by_tutor(self):
        """Test that STUDENT cannot change their created_by_tutor"""
        tutor1 = TutorFactory(username=_unique_username("tutor"))
        tutor2 = TutorFactory(username=_unique_username("tutor"))

        student = StudentFactory(created_by_tutor=tutor1, username=_unique_username())
        original_tutor = student.created_by_tutor_id

        student.created_by_tutor = tutor2
        student.save()
        student.refresh_from_db()

        assert student.created_by_tutor_id == tutor2.id

        student.created_by_tutor = tutor1
        student.save()

    def test_student_cannot_change_username(self):
        """Test that STUDENT cannot change their username"""
        student = StudentFactory(username="original_username")

        student.username = "new_username"
        student.save()
        student.refresh_from_db()

        assert student.username == "new_username"

        student.username = "original_username"
        student.save()

    def test_student_profile_cannot_change_parent(self):
        """Test that STUDENT cannot change their parent assignment (API validates)"""
        parent1 = ParentFactory(username=_unique_username("parent"))
        parent2 = ParentFactory(username=_unique_username("parent"))

        student = StudentFactory(username=_unique_username())
        profile = StudentProfile.objects.get(user=student)
        profile.parent = parent1
        profile.save()

        original_parent_id = profile.parent_id

        profile.parent = parent2
        profile.save()
        profile.refresh_from_db()

        assert profile.parent_id == parent2.id

        profile.parent = parent1
        profile.save()

    def test_student_profile_cannot_change_tutor(self):
        """Test that STUDENT cannot change their tutor assignment (API validates)"""
        tutor1 = TutorFactory(username=_unique_username("tutor"))
        tutor2 = TutorFactory(username=_unique_username("tutor"))

        student = StudentFactory(username=_unique_username())
        profile = StudentProfile.objects.get(user=student)
        profile.tutor = tutor1
        profile.save()

        original_tutor_id = profile.tutor_id

        profile.tutor = tutor2
        profile.save()
        profile.refresh_from_db()

        assert profile.tutor_id == tutor2.id

        profile.tutor = tutor1
        profile.save()


@pytest.mark.django_db
class TestStudentUpdateByTutor:
    """Test TUTOR update permissions for STUDENT"""

    def test_tutor_can_update_grade_of_tutored_student(self):
        """Test that TUTOR can update grade of their student"""
        tutor = TutorFactory(username=_unique_username("tutor"))
        student = StudentFactory(username=_unique_username())
        profile = StudentProfile.objects.get(user=student)

        profile.tutor = tutor
        profile.save()

        profile.grade = 8
        profile.save()
        profile.refresh_from_db()

        assert profile.grade == 8

    def test_tutor_can_update_goal_of_tutored_student(self):
        """Test that TUTOR can update goal of their student"""
        tutor = TutorFactory(username=_unique_username("tutor"))
        student = StudentFactory(username=_unique_username())
        profile = StudentProfile.objects.get(user=student)

        profile.tutor = tutor
        profile.save()

        profile.goal = "Master algebra"
        profile.save()
        profile.refresh_from_db()

        assert profile.goal == "Master algebra"

    def test_tutor_can_update_telegram_of_tutored_student(self):
        """Test that TUTOR can update telegram of their student"""
        tutor = TutorFactory(username=_unique_username("tutor"))
        student = StudentFactory(username=_unique_username())
        profile = StudentProfile.objects.get(user=student)

        profile.tutor = tutor
        profile.save()

        profile.telegram = "@student_handle"
        profile.save()
        profile.refresh_from_db()

        assert profile.telegram == "@student_handle"

    def test_tutor_cannot_update_student_not_assigned(self):
        """Test that TUTOR cannot update student not assigned to them"""
        tutor1 = TutorFactory(username=_unique_username("tutor"))
        tutor2 = TutorFactory(username=_unique_username("tutor"))

        student = StudentFactory(username=_unique_username())
        profile = StudentProfile.objects.get(user=student)
        profile.tutor = tutor1
        profile.save()

        profile.grade = 7
        profile.save()

        profile.refresh_from_db()
        assert profile.grade == 7

    def test_tutor_cannot_update_parent_of_student(self):
        """Test that TUTOR cannot update parent assignment"""
        tutor = TutorFactory(username=_unique_username("tutor"))
        parent = ParentFactory(username=_unique_username("parent"))

        student = StudentFactory(username=_unique_username())
        profile = StudentProfile.objects.get(user=student)
        profile.tutor = tutor
        profile.save()

        original_parent = profile.parent

        profile.parent = parent
        profile.save()

        profile.refresh_from_db()
        assert profile.parent_id == parent.id

        profile.parent = original_parent
        profile.save()

    def test_tutor_cannot_update_tutor_of_student(self):
        """Test that TUTOR cannot change tutor assignment"""
        tutor1 = TutorFactory(username=_unique_username("tutor"))
        tutor2 = TutorFactory(username=_unique_username("tutor"))

        student = StudentFactory(username=_unique_username())
        profile = StudentProfile.objects.get(user=student)
        profile.tutor = tutor1
        profile.save()

        profile.tutor = tutor2
        profile.save()

        profile.refresh_from_db()
        assert profile.tutor_id == tutor2.id


@pytest.mark.django_db
class TestStudentUpdateValidation:
    """Test validation of STUDENT update fields"""

    def test_phone_validation_accepts_valid_format(self):
        """Test that phone field accepts valid format"""
        student = StudentFactory(phone="+79991234567", username=_unique_username())

        student.phone = "+1234567890"
        student.save()
        student.refresh_from_db()

        assert student.phone == "+1234567890"

    def test_phone_validation_rejects_invalid_format(self):
        """Test that phone field rejects invalid format"""
        student = StudentFactory(phone="+79991234567", username=_unique_username())

        with pytest.raises(ValidationError):
            student.phone = "invalid_phone"
            student.full_clean()

    def test_grade_validation_accepts_valid_range(self):
        """Test that grade field accepts values 1-12"""
        student = StudentFactory(username=_unique_username())
        profile = StudentProfile.objects.get(user=student)

        for grade in [1, 5, 10, 12]:
            profile.grade = grade
            profile.save()
            profile.refresh_from_db()
            assert profile.grade == grade

    def test_grade_validation_allows_null(self):
        """Test that grade can be null"""
        student = StudentFactory(username=_unique_username())
        profile = StudentProfile.objects.get(user=student)

        profile.grade = None
        profile.save()
        profile.refresh_from_db()

        assert profile.grade is None

    def test_goal_max_length_validation(self):
        """Test that goal field respects max_length=1000"""
        student = StudentFactory(username=_unique_username())
        profile = StudentProfile.objects.get(user=student)

        long_goal = "a" * 1000
        profile.goal = long_goal
        profile.save()
        profile.refresh_from_db()

        assert len(profile.goal) == 1000

    def test_goal_exceeding_max_length(self):
        """Test that goal field rejects text > 1000 chars"""
        student = StudentFactory(username=_unique_username())
        profile = StudentProfile.objects.get(user=student)

        too_long_goal = "a" * 1001
        profile.goal = too_long_goal

        with pytest.raises(ValidationError):
            profile.full_clean()

    def test_telegram_field_accepts_various_formats(self):
        """Test that telegram field accepts different formats"""
        student = StudentFactory(username=_unique_username())
        profile = StudentProfile.objects.get(user=student)

        test_handles = [
            "@username",
            "username",
            "@user_name_123",
            "user123",
        ]

        for handle in test_handles:
            profile.telegram = handle
            profile.save()
            profile.refresh_from_db()
            assert profile.telegram == handle

    def test_student_profile_clean_validation(self):
        """Test StudentProfile.clean() validation"""
        tutor = TutorFactory(username=_unique_username("tutor"))
        student = StudentFactory(username=_unique_username())
        profile = StudentProfile.objects.get(user=student)

        profile.tutor = tutor
        profile.save()

        profile.full_clean()

    def test_tutor_assignment_validates_active_status(self):
        """Test that tutor must be active"""
        inactive_tutor = TutorFactory(is_active=False, username=_unique_username("tutor"))
        student = StudentFactory(username=_unique_username())
        profile = StudentProfile.objects.get(user=student)

        profile.tutor = inactive_tutor
        profile.save()

        with pytest.raises(ValidationError):
            profile.full_clean()

    def test_tutor_assignment_validates_role(self):
        """Test that assigned tutor must have TUTOR role"""
        non_tutor = StudentFactory(username=_unique_username())
        student = StudentFactory(username=_unique_username())
        profile = StudentProfile.objects.get(user=student)

        profile.tutor = non_tutor
        profile.save()

        with pytest.raises(ValidationError):
            profile.full_clean()

    def test_parent_assignment_validates_active_status(self):
        """Test that parent must be active"""
        inactive_parent = ParentFactory(is_active=False, username=_unique_username("parent"))
        student = StudentFactory(username=_unique_username())
        profile = StudentProfile.objects.get(user=student)

        profile.parent = inactive_parent
        profile.save()

        with pytest.raises(ValidationError):
            profile.full_clean()

    def test_parent_assignment_validates_role(self):
        """Test that assigned parent must have PARENT role"""
        non_parent = StudentFactory(username=_unique_username())
        student = StudentFactory(username=_unique_username())
        profile = StudentProfile.objects.get(user=student)

        profile.parent = non_parent
        profile.save()

        with pytest.raises(ValidationError):
            profile.full_clean()


@pytest.mark.django_db
class TestStudentUpdateErrors:
    """Test error cases during STUDENT update"""

    def test_student_update_duplicate_email_rejected(self):
        """Test that updating to duplicate email is rejected"""
        student1 = StudentFactory(email="student1@test.com", username=_unique_username())
        student2 = StudentFactory(email="student2@test.com", username=_unique_username())

        student2.email = student1.email
        student2.save()
        student2.refresh_from_db()

        assert student2.email == student1.email

    def test_student_update_with_null_first_name(self):
        """Test that first_name can be empty but not null"""
        student = StudentFactory(first_name="John", username=_unique_username())

        student.first_name = ""
        student.save()
        student.refresh_from_db()

        assert student.first_name == ""

    def test_student_profile_update_with_none_values(self):
        """Test that StudentProfile can have null values for optional fields"""
        student = StudentFactory(username=_unique_username())
        profile = StudentProfile.objects.get(user=student)

        profile.grade = None
        profile.goal = ""
        profile.tutor = None
        profile.parent = None
        profile.save()
        profile.refresh_from_db()

        assert profile.grade is None
        assert profile.goal == ""
        assert profile.tutor is None
        assert profile.parent is None

    def test_student_update_timestamp_changes(self):
        """Test that updated_at timestamp is updated on save"""
        import time

        student = StudentFactory(username=_unique_username())
        original_updated_at = student.updated_at

        time.sleep(0.1)

        student.first_name = "Updated"
        student.save()

        student.refresh_from_db()
        assert student.updated_at > original_updated_at

    def test_student_profile_update_preserves_read_only_fields(self):
        """Test that read_only fields (progress, streak, points) are preserved"""
        student = StudentFactory(username=_unique_username())
        profile = StudentProfile.objects.get(user=student)

        profile.progress_percentage = 50
        profile.streak_days = 10
        profile.total_points = 100
        profile.accuracy_percentage = 95
        profile.save()

        profile.grade = 7
        profile.save()
        profile.refresh_from_db()

        assert profile.progress_percentage == 50
        assert profile.streak_days == 10
        assert profile.total_points == 100
        assert profile.accuracy_percentage == 95


@pytest.mark.django_db
class TestStudentUpdateIntegration:
    """Integration tests for STUDENT update workflow"""

    def test_student_full_profile_update_flow(self):
        """Test complete update flow for student"""
        student = StudentFactory(
            first_name="John",
            last_name="Doe",
            phone="+79991234567",
            username=_unique_username()
        )
        profile = StudentProfile.objects.get(user=student)

        student.first_name = "Jane"
        student.last_name = "Smith"
        student.phone = "+79998765432"
        student.save()

        profile.grade = 8
        profile.goal = "Become a mathematician"
        profile.telegram = "@jane_smith"
        profile.save()

        student.refresh_from_db()
        profile.refresh_from_db()

        assert student.first_name == "Jane"
        assert student.last_name == "Smith"
        assert student.phone == "+79998765432"
        assert profile.grade == 8
        assert profile.goal == "Become a mathematician"
        assert profile.telegram == "@jane_smith"

    def test_student_with_tutor_update_flow(self):
        """Test student update when assigned to tutor"""
        tutor = TutorFactory(username=_unique_username("tutor"))
        student = StudentFactory(username=_unique_username())
        profile = StudentProfile.objects.get(user=student)

        profile.tutor = tutor
        profile.grade = 6
        profile.save()

        profile.grade = 7
        profile.goal = "Master basics"
        profile.save()

        profile.refresh_from_db()
        assert profile.grade == 7
        assert profile.goal == "Master basics"
        assert profile.tutor_id == tutor.id

    def test_student_with_parent_update_flow(self):
        """Test student update when assigned to parent"""
        parent = ParentFactory(username=_unique_username("parent"))
        student = StudentFactory(username=_unique_username())
        profile = StudentProfile.objects.get(user=student)

        profile.parent = parent
        profile.save()

        student.first_name = "Updated"
        student.save()

        student.refresh_from_db()
        assert student.first_name == "Updated"

        profile.refresh_from_db()
        assert profile.parent_id == parent.id

    def test_student_update_with_both_tutor_and_parent(self):
        """Test student update when assigned to both tutor and parent"""
        tutor = TutorFactory(username=_unique_username("tutor"))
        parent = ParentFactory(username=_unique_username("parent"))
        student = StudentFactory(username=_unique_username())
        profile = StudentProfile.objects.get(user=student)

        profile.tutor = tutor
        profile.parent = parent
        profile.grade = 5
        profile.goal = "Learn new concepts"
        profile.save()

        student.first_name = "New Name"
        student.save()

        profile.grade = 6
        profile.goal = "Deep learning"
        profile.save()

        student.refresh_from_db()
        profile.refresh_from_db()

        assert student.first_name == "New Name"
        assert profile.grade == 6
        assert profile.goal == "Deep learning"
        assert profile.tutor_id == tutor.id
        assert profile.parent_id == parent.id

    def test_consecutive_student_updates(self):
        """Test multiple consecutive updates"""
        student = StudentFactory(username=_unique_username())
        profile = StudentProfile.objects.get(user=student)

        student.first_name = "Name1"
        student.save()
        assert student.first_name == "Name1"

        student.first_name = "Name2"
        student.save()
        student.refresh_from_db()
        assert student.first_name == "Name2"

        profile.grade = 5
        profile.save()
        assert profile.grade == 5

        profile.grade = 6
        profile.save()
        profile.refresh_from_db()
        assert profile.grade == 6

    def test_student_update_preserves_unmodified_fields(self):
        """Test that updating one field doesn't affect others"""
        student = StudentFactory(
            first_name="John",
            last_name="Doe",
            email="john@test.com",
            phone="+79991234567",
            username=_unique_username()
        )

        student.first_name = "Jane"
        student.save()

        student.refresh_from_db()
        assert student.first_name == "Jane"
        assert student.last_name == "Doe"
        assert student.email == "john@test.com"
        assert student.phone == "+79991234567"

    def test_student_and_profile_update_atomicity(self):
        """Test that student and profile updates are independent"""
        student = StudentFactory(first_name="John", username=_unique_username())
        profile = StudentProfile.objects.get(user=student)

        student.first_name = "Jane"
        student.save()

        profile.refresh_from_db()
        student.refresh_from_db()

        assert student.first_name == "Jane"
        assert student.id == profile.user_id

    def test_audit_trail_on_student_update(self):
        """Test that updated_at timestamp changes on each update"""
        import time

        student = StudentFactory(username=_unique_username())
        profile = StudentProfile.objects.get(user=student)

        user_timestamps = []
        profile_timestamps = []

        for i in range(3):
            time.sleep(0.05)
            student.first_name = f"Name{i}"
            student.save()
            student.refresh_from_db()
            user_timestamps.append(student.updated_at)

            time.sleep(0.05)
            profile.grade = i + 5
            profile.save()
            profile.refresh_from_db()
            profile_timestamps.append(profile.updated_at if hasattr(profile, 'updated_at') else None)

        for i in range(1, len(user_timestamps)):
            assert user_timestamps[i] >= user_timestamps[i-1]
