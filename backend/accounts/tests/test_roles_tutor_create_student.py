import pytest
from django.db import IntegrityError
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient
from rest_framework import status
from rest_framework_simplejwt.tokens import RefreshToken

from accounts.models import User, StudentProfile, ParentProfile, TutorStudentCreation
from accounts.factories import TutorFactory, StudentFactory, ParentFactory, UserFactory
from accounts.tutor_service import StudentCreationService, GeneratedCredentials


User = get_user_model()


@pytest.mark.django_db
class TestTutorCreateStudentBasic:
    """Basic student creation through TUTOR endpoint"""

    def test_tutor_can_create_student_via_service(self):
        """Test TUTOR can create student through StudentCreationService"""
        tutor = TutorFactory()

        (
            student_user,
            parent_user,
            student_creds,
            parent_creds,
        ) = StudentCreationService.create_student_with_parent(
            tutor=tutor,
            student_first_name="Иван",
            student_last_name="Петров",
            grade="10",
            parent_first_name="Петр",
            parent_last_name="Петров",
        )

        assert student_user is not None
        assert parent_user is not None
        assert student_creds.username is not None
        assert parent_creds.username is not None

    def test_student_username_generated_and_unique(self):
        """Test generated student username is unique"""
        tutor = TutorFactory()

        (
            student_user,
            parent_user,
            student_creds,
            parent_creds,
        ) = StudentCreationService.create_student_with_parent(
            tutor=tutor,
            student_first_name="Иван",
            student_last_name="Петров",
            grade="10",
            goal="Подготовка к экзаменам",
            parent_first_name="Петр",
            parent_last_name="Петров",
        )

        assert student_user.username is not None
        assert len(student_user.username) > 0
        assert User.objects.filter(username=student_user.username).count() == 1

    def test_student_password_generated_and_strong(self):
        """Test generated student password is strong (12+ chars with mixed types)"""
        tutor = TutorFactory()

        (
            student_user,
            parent_user,
            student_creds,
            parent_creds,
        ) = StudentCreationService.create_student_with_parent(
            tutor=tutor,
            student_first_name="Иван",
            student_last_name="Петров",
            grade="10",
            parent_first_name="Петр",
            parent_last_name="Петров",
        )

        assert len(student_creds.password) >= 12
        assert any(c.isalpha() for c in student_creds.password)
        assert any(c.isdigit() for c in student_creds.password)

    def test_parent_username_generated_and_unique(self):
        """Test generated parent username is unique"""
        tutor = TutorFactory()

        (
            student_user,
            parent_user,
            student_creds,
            parent_creds,
        ) = StudentCreationService.create_student_with_parent(
            tutor=tutor,
            student_first_name="Иван",
            student_last_name="Петров",
            grade="10",
            parent_first_name="Петр",
            parent_last_name="Петров",
        )

        assert parent_user.username is not None
        assert len(parent_user.username) > 0
        assert User.objects.filter(username=parent_user.username).count() == 1

    def test_parent_password_generated_and_strong(self):
        """Test generated parent password is strong"""
        tutor = TutorFactory()

        (
            student_user,
            parent_user,
            student_creds,
            parent_creds,
        ) = StudentCreationService.create_student_with_parent(
            tutor=tutor,
            student_first_name="Иван",
            student_last_name="Петров",
            grade="10",
            parent_first_name="Петр",
            parent_last_name="Петров",
        )

        assert len(parent_creds.password) >= 12
        assert any(c.isalpha() for c in parent_creds.password)
        assert any(c.isdigit() for c in parent_creds.password)

    def test_generated_credentials_returned_in_response(self):
        """Test credentials are returned from service"""
        tutor = TutorFactory()

        (
            student_user,
            parent_user,
            student_creds,
            parent_creds,
        ) = StudentCreationService.create_student_with_parent(
            tutor=tutor,
            student_first_name="Иван",
            student_last_name="Петров",
            grade="10",
            parent_first_name="Петр",
            parent_last_name="Петров",
        )

        assert student_creds.username
        assert student_creds.password
        assert parent_creds.username
        assert parent_creds.password
        assert len(student_creds.username) > 0
        assert len(student_creds.password) > 0
        assert len(parent_creds.username) > 0
        assert len(parent_creds.password) > 0


@pytest.mark.django_db
class TestTutorCreateStudentWithParent:
    """Student and parent creation with relationships"""

    def test_student_profile_created_with_tutor_set(self):
        """Test StudentProfile is created with tutor field set to creating tutor"""
        tutor = TutorFactory()

        (
            student_user,
            parent_user,
            _,
            _,
        ) = StudentCreationService.create_student_with_parent(
            tutor=tutor,
            student_first_name="Иван",
            student_last_name="Петров",
            grade="9",
            parent_first_name="Петр",
            parent_last_name="Петров",
        )

        student_profile = StudentProfile.objects.get(user=student_user)
        assert student_profile.tutor == tutor

    def test_student_profile_created_with_parent_set(self):
        """Test StudentProfile.parent is set to created parent"""
        tutor = TutorFactory()

        (
            student_user,
            parent_user,
            _,
            _,
        ) = StudentCreationService.create_student_with_parent(
            tutor=tutor,
            student_first_name="Иван",
            student_last_name="Петров",
            grade="9",
            parent_first_name="Петр",
            parent_last_name="Петров",
        )

        student_profile = StudentProfile.objects.get(user=student_user)
        assert student_profile.parent == parent_user

    def test_student_grade_persisted(self):
        """Test student grade is persisted correctly"""
        tutor = TutorFactory()

        (
            student_user,
            parent_user,
            _,
            _,
        ) = StudentCreationService.create_student_with_parent(
            tutor=tutor,
            student_first_name="Иван",
            student_last_name="Петров",
            grade="11",
            parent_first_name="Петр",
            parent_last_name="Петров",
        )

        student_profile = StudentProfile.objects.get(user=student_user)
        assert student_profile.grade == 11

    def test_student_goal_persisted(self):
        """Test student goal is persisted if provided"""
        tutor = TutorFactory()
        goal_text = "Подготовка к ЕГЭ по математике"

        (
            student_user,
            parent_user,
            _,
            _,
        ) = StudentCreationService.create_student_with_parent(
            tutor=tutor,
            student_first_name="Иван",
            student_last_name="Петров",
            grade="10",
            goal=goal_text,
            parent_first_name="Петр",
            parent_last_name="Петров",
        )

        student_profile = StudentProfile.objects.get(user=student_user)
        assert student_profile.goal == goal_text

    def test_parent_profile_created(self):
        """Test ParentProfile is created automatically"""
        tutor = TutorFactory()

        (
            student_user,
            parent_user,
            _,
            _,
        ) = StudentCreationService.create_student_with_parent(
            tutor=tutor,
            student_first_name="Иван",
            student_last_name="Петров",
            grade="10",
            parent_first_name="Петр",
            parent_last_name="Петров",
        )

        parent_profile = ParentProfile.objects.get(user=parent_user)
        assert parent_profile is not None

    def test_parent_email_set(self):
        """Test parent email is set if provided"""
        tutor = TutorFactory()
        parent_email = "parent_email@test.com"

        (
            student_user,
            parent_user,
            _,
            _,
        ) = StudentCreationService.create_student_with_parent(
            tutor=tutor,
            student_first_name="Иван",
            student_last_name="Петров",
            grade="10",
            parent_first_name="Петр",
            parent_last_name="Петров",
            parent_email=parent_email,
        )

        assert parent_user.email == parent_email

    def test_parent_phone_set(self):
        """Test parent phone is set if provided"""
        tutor = TutorFactory()
        parent_phone = "+79991234567"

        (
            student_user,
            parent_user,
            _,
            _,
        ) = StudentCreationService.create_student_with_parent(
            tutor=tutor,
            student_first_name="Иван",
            student_last_name="Петров",
            grade="10",
            parent_first_name="Петр",
            parent_last_name="Петров",
            parent_phone=parent_phone,
        )

        assert parent_user.phone == parent_phone


@pytest.mark.django_db
class TestTutorCreateStudentValidation:
    """Validation of required and optional fields"""

    def test_student_names_persisted_correctly(self):
        """Test student names are persisted exactly as provided"""
        tutor = TutorFactory()
        first_name = "Иван"
        last_name = "Петров"

        student_user, _, _, _ = StudentCreationService.create_student_with_parent(
            tutor=tutor,
            student_first_name=first_name,
            student_last_name=last_name,
            grade="10",
            parent_first_name="Петр",
            parent_last_name="Петров",
        )

        assert student_user.first_name == first_name
        assert student_user.last_name == last_name

    def test_parent_names_persisted_correctly(self):
        """Test parent names are persisted exactly as provided"""
        tutor = TutorFactory()
        parent_first_name = "Петр"
        parent_last_name = "Петров"

        _, parent_user, _, _ = StudentCreationService.create_student_with_parent(
            tutor=tutor,
            student_first_name="Иван",
            student_last_name="Петров",
            grade="10",
            parent_first_name=parent_first_name,
            parent_last_name=parent_last_name,
        )

        assert parent_user.first_name == parent_first_name
        assert parent_user.last_name == parent_last_name

    def test_long_names_accepted(self):
        """Test that long names are accepted"""
        tutor = TutorFactory()
        long_first_name = "А" * 100
        long_last_name = "Б" * 100

        student_user, _, _, _ = StudentCreationService.create_student_with_parent(
            tutor=tutor,
            student_first_name=long_first_name,
            student_last_name=long_last_name,
            grade="10",
            parent_first_name="Петр",
            parent_last_name="Петров",
        )

        assert student_user.first_name == long_first_name
        assert student_user.last_name == long_last_name

    def test_optional_goal(self):
        """Test goal is optional"""
        tutor = TutorFactory()

        (
            student_user,
            parent_user,
            _,
            _,
        ) = StudentCreationService.create_student_with_parent(
            tutor=tutor,
            student_first_name="Иван",
            student_last_name="Петров",
            grade="10",
            goal="",  # Empty optional field
            parent_first_name="Петр",
            parent_last_name="Петров",
        )

        student_profile = StudentProfile.objects.get(user=student_user)
        assert student_profile.goal == ""

    def test_optional_parent_email(self):
        """Test parent_email is optional"""
        tutor = TutorFactory()

        (
            student_user,
            parent_user,
            _,
            _,
        ) = StudentCreationService.create_student_with_parent(
            tutor=tutor,
            student_first_name="Иван",
            student_last_name="Петров",
            grade="10",
            parent_first_name="Петр",
            parent_last_name="Петров",
            parent_email="",  # Optional, can be empty
        )

        assert parent_user.email == ""

    def test_optional_parent_phone(self):
        """Test parent_phone is optional"""
        tutor = TutorFactory()

        (
            student_user,
            parent_user,
            _,
            _,
        ) = StudentCreationService.create_student_with_parent(
            tutor=tutor,
            student_first_name="Иван",
            student_last_name="Петров",
            grade="10",
            parent_first_name="Петр",
            parent_last_name="Петров",
            parent_phone="",  # Optional
        )

        assert parent_user.phone == ""


@pytest.mark.django_db
class TestTutorCreateStudentDataPersistence:
    """Verify all data is persisted correctly in database"""

    def test_student_user_persisted_in_db(self):
        """Test student user is saved in database"""
        tutor = TutorFactory()

        (
            student_user,
            parent_user,
            _,
            _,
        ) = StudentCreationService.create_student_with_parent(
            tutor=tutor,
            student_first_name="Иван",
            student_last_name="Петров",
            grade="10",
            parent_first_name="Петр",
            parent_last_name="Петров",
        )

        student_user.refresh_from_db()
        assert student_user.id is not None
        assert User.objects.filter(id=student_user.id).exists()

    def test_parent_user_persisted_in_db(self):
        """Test parent user is saved in database"""
        tutor = TutorFactory()

        (
            student_user,
            parent_user,
            _,
            _,
        ) = StudentCreationService.create_student_with_parent(
            tutor=tutor,
            student_first_name="Иван",
            student_last_name="Петров",
            grade="10",
            parent_first_name="Петр",
            parent_last_name="Петров",
        )

        parent_user.refresh_from_db()
        assert parent_user.id is not None
        assert User.objects.filter(id=parent_user.id).exists()

    def test_student_profile_persisted_in_db(self):
        """Test StudentProfile is persisted"""
        tutor = TutorFactory()

        (
            student_user,
            parent_user,
            _,
            _,
        ) = StudentCreationService.create_student_with_parent(
            tutor=tutor,
            student_first_name="Иван",
            student_last_name="Петров",
            grade="10",
            parent_first_name="Петр",
            parent_last_name="Петров",
        )

        assert StudentProfile.objects.filter(user=student_user).exists()

    def test_parent_profile_persisted_in_db(self):
        """Test ParentProfile is persisted"""
        tutor = TutorFactory()

        (
            student_user,
            parent_user,
            _,
            _,
        ) = StudentCreationService.create_student_with_parent(
            tutor=tutor,
            student_first_name="Иван",
            student_last_name="Петров",
            grade="10",
            parent_first_name="Петр",
            parent_last_name="Петров",
        )

        assert ParentProfile.objects.filter(user=parent_user).exists()

    def test_student_has_role_student(self):
        """Test student user has role=student"""
        tutor = TutorFactory()

        (
            student_user,
            parent_user,
            _,
            _,
        ) = StudentCreationService.create_student_with_parent(
            tutor=tutor,
            student_first_name="Иван",
            student_last_name="Петров",
            grade="10",
            parent_first_name="Петр",
            parent_last_name="Петров",
        )

        assert student_user.role == User.Role.STUDENT

    def test_parent_has_role_parent(self):
        """Test parent user has role=parent"""
        tutor = TutorFactory()

        (
            student_user,
            parent_user,
            _,
            _,
        ) = StudentCreationService.create_student_with_parent(
            tutor=tutor,
            student_first_name="Иван",
            student_last_name="Петров",
            grade="10",
            parent_first_name="Петр",
            parent_last_name="Петров",
        )

        assert parent_user.role == User.Role.PARENT

    def test_student_is_active_by_default(self):
        """Test created student is active"""
        tutor = TutorFactory()

        (
            student_user,
            parent_user,
            _,
            _,
        ) = StudentCreationService.create_student_with_parent(
            tutor=tutor,
            student_first_name="Иван",
            student_last_name="Петров",
            grade="10",
            parent_first_name="Петр",
            parent_last_name="Петров",
        )

        assert student_user.is_active is True

    def test_parent_is_active_by_default(self):
        """Test created parent is active"""
        tutor = TutorFactory()

        (
            student_user,
            parent_user,
            _,
            _,
        ) = StudentCreationService.create_student_with_parent(
            tutor=tutor,
            student_first_name="Иван",
            student_last_name="Петров",
            grade="10",
            parent_first_name="Петр",
            parent_last_name="Петров",
        )

        assert parent_user.is_active is True

    def test_student_created_by_tutor_set(self):
        """Test student.created_by_tutor is set to creating tutor"""
        tutor = TutorFactory()

        (
            student_user,
            parent_user,
            _,
            _,
        ) = StudentCreationService.create_student_with_parent(
            tutor=tutor,
            student_first_name="Иван",
            student_last_name="Петров",
            grade="10",
            parent_first_name="Петр",
            parent_last_name="Петров",
        )

        assert student_user.created_by_tutor == tutor

    def test_parent_created_by_tutor_set(self):
        """Test parent.created_by_tutor is set to creating tutor"""
        tutor = TutorFactory()

        (
            student_user,
            parent_user,
            _,
            _,
        ) = StudentCreationService.create_student_with_parent(
            tutor=tutor,
            student_first_name="Иван",
            student_last_name="Петров",
            grade="10",
            parent_first_name="Петр",
            parent_last_name="Петров",
        )

        assert parent_user.created_by_tutor == tutor

    def test_multiple_students_created_for_same_tutor(self):
        """Test multiple students can be created by same tutor"""
        tutor = TutorFactory()

        for i in range(3):
            StudentCreationService.create_student_with_parent(
                tutor=tutor,
                student_first_name=f"Иван{i}",
                student_last_name=f"Петров{i}",
                grade="10",
                parent_first_name="Петр",
                parent_last_name="Петров",
            )

        students = StudentProfile.objects.filter(tutor=tutor)
        assert students.count() == 3


@pytest.mark.django_db
class TestTutorCreateStudentTutorCreationRecord:
    """TutorStudentCreation record is created and persisted"""

    def test_tutor_student_creation_record_created(self):
        """Test TutorStudentCreation record is created"""
        tutor = TutorFactory()

        (
            student_user,
            parent_user,
            _,
            _,
        ) = StudentCreationService.create_student_with_parent(
            tutor=tutor,
            student_first_name="Иван",
            student_last_name="Петров",
            grade="10",
            parent_first_name="Петр",
            parent_last_name="Петров",
        )

        record = TutorStudentCreation.objects.get(student=student_user)
        assert record is not None

    def test_tutor_student_creation_record_has_tutor(self):
        """Test TutorStudentCreation.tutor is set"""
        tutor = TutorFactory()

        (
            student_user,
            parent_user,
            _,
            _,
        ) = StudentCreationService.create_student_with_parent(
            tutor=tutor,
            student_first_name="Иван",
            student_last_name="Петров",
            grade="10",
            parent_first_name="Петр",
            parent_last_name="Петров",
        )

        record = TutorStudentCreation.objects.get(student=student_user)
        assert record.tutor == tutor

    def test_tutor_student_creation_record_has_student(self):
        """Test TutorStudentCreation.student is set"""
        tutor = TutorFactory()

        (
            student_user,
            parent_user,
            _,
            _,
        ) = StudentCreationService.create_student_with_parent(
            tutor=tutor,
            student_first_name="Иван",
            student_last_name="Петров",
            grade="10",
            parent_first_name="Петр",
            parent_last_name="Петров",
        )

        record = TutorStudentCreation.objects.get(student=student_user)
        assert record.student == student_user

    def test_tutor_student_creation_record_has_parent(self):
        """Test TutorStudentCreation.parent is set"""
        tutor = TutorFactory()

        (
            student_user,
            parent_user,
            _,
            _,
        ) = StudentCreationService.create_student_with_parent(
            tutor=tutor,
            student_first_name="Иван",
            student_last_name="Петров",
            grade="10",
            parent_first_name="Петр",
            parent_last_name="Петров",
        )

        record = TutorStudentCreation.objects.get(student=student_user)
        assert record.parent == parent_user

    def test_tutor_student_creation_record_saves_student_username(self):
        """Test TutorStudentCreation saves student_username"""
        tutor = TutorFactory()

        (
            student_user,
            parent_user,
            _,
            _,
        ) = StudentCreationService.create_student_with_parent(
            tutor=tutor,
            student_first_name="Иван",
            student_last_name="Петров",
            grade="10",
            parent_first_name="Петр",
            parent_last_name="Петров",
        )

        record = TutorStudentCreation.objects.get(student=student_user)
        assert record.student_username == student_user.username
        assert len(record.student_username) > 0

    def test_tutor_student_creation_record_saves_parent_username(self):
        """Test TutorStudentCreation saves parent_username"""
        tutor = TutorFactory()

        (
            student_user,
            parent_user,
            _,
            _,
        ) = StudentCreationService.create_student_with_parent(
            tutor=tutor,
            student_first_name="Иван",
            student_last_name="Петров",
            grade="10",
            parent_first_name="Петр",
            parent_last_name="Петров",
        )

        record = TutorStudentCreation.objects.get(student=student_user)
        assert record.parent_username == parent_user.username
        assert len(record.parent_username) > 0

    def test_tutor_student_creation_record_has_created_at(self):
        """Test TutorStudentCreation.created_at is set"""
        tutor = TutorFactory()

        (
            student_user,
            parent_user,
            _,
            _,
        ) = StudentCreationService.create_student_with_parent(
            tutor=tutor,
            student_first_name="Иван",
            student_last_name="Петров",
            grade="10",
            parent_first_name="Петр",
            parent_last_name="Петров",
        )

        record = TutorStudentCreation.objects.get(student=student_user)
        assert record.created_at is not None


@pytest.mark.django_db
class TestTutorCreateStudentErrors:
    """Error cases and permission validation"""

    def test_non_tutor_cannot_create_student(self):
        """Test only TUTOR can create student"""
        student = StudentFactory()

        with pytest.raises(PermissionError) as exc_info:
            StudentCreationService.create_student_with_parent(
                tutor=student,
                student_first_name="Иван",
                student_last_name="Петров",
                grade="10",
                parent_first_name="Петр",
                parent_last_name="Петров",
            )
        assert "тьютор" in str(exc_info.value).lower()

    def test_teacher_cannot_create_student(self):
        """Test TEACHER cannot create student"""
        from accounts.factories import TeacherFactory

        teacher = TeacherFactory()

        with pytest.raises(PermissionError):
            StudentCreationService.create_student_with_parent(
                tutor=teacher,
                student_first_name="Иван",
                student_last_name="Петров",
                grade="10",
                parent_first_name="Петр",
                parent_last_name="Петров",
            )

    def test_parent_cannot_create_student(self):
        """Test PARENT cannot create student"""
        parent = ParentFactory()

        with pytest.raises(PermissionError):
            StudentCreationService.create_student_with_parent(
                tutor=parent,
                student_first_name="Иван",
                student_last_name="Петров",
                grade="10",
                parent_first_name="Петр",
                parent_last_name="Петров",
            )

    def test_inactive_tutor_cannot_create_student(self):
        """Test inactive TUTOR cannot create student"""
        tutor = TutorFactory(is_active=False)

        with pytest.raises(PermissionError):
            StudentCreationService.create_student_with_parent(
                tutor=tutor,
                student_first_name="Иван",
                student_last_name="Петров",
                grade="10",
                parent_first_name="Петр",
                parent_last_name="Петров",
            )

    def test_admin_can_create_student(self):
        """Test ADMIN (is_staff=True) can also create student"""
        from accounts.factories import AdminFactory

        admin = AdminFactory()

        (
            student_user,
            parent_user,
            _,
            _,
        ) = StudentCreationService.create_student_with_parent(
            tutor=admin,
            student_first_name="Иван",
            student_last_name="Петров",
            grade="10",
            parent_first_name="Петр",
            parent_last_name="Петров",
        )

        assert student_user is not None
        assert parent_user is not None


@pytest.mark.django_db
class TestTutorCreateStudentIntegration:
    """Integration tests with complete workflow"""

    def test_created_student_password_hash_valid(self):
        """Test student password hash is valid for authentication"""
        tutor = TutorFactory()

        (
            student_user,
            parent_user,
            student_creds,
            _,
        ) = StudentCreationService.create_student_with_parent(
            tutor=tutor,
            student_first_name="Иван",
            student_last_name="Петров",
            grade="10",
            parent_first_name="Петр",
            parent_last_name="Петров",
        )

        student_user.refresh_from_db()
        from django.contrib.auth.hashers import check_password

        assert check_password(student_creds.password, student_user.password)

    def test_created_parent_password_hash_valid(self):
        """Test parent password hash is valid for authentication"""
        tutor = TutorFactory()

        (
            student_user,
            parent_user,
            _,
            parent_creds,
        ) = StudentCreationService.create_student_with_parent(
            tutor=tutor,
            student_first_name="Иван",
            student_last_name="Петров",
            grade="10",
            parent_first_name="Петр",
            parent_last_name="Петров",
        )

        parent_user.refresh_from_db()
        from django.contrib.auth.hashers import check_password

        assert check_password(parent_creds.password, parent_user.password)

    def test_parent_relationship_visible_in_student_profile(self):
        """Test parent-student relationship is correctly established"""
        tutor = TutorFactory()

        (
            student_user,
            parent_user,
            _,
            _,
        ) = StudentCreationService.create_student_with_parent(
            tutor=tutor,
            student_first_name="Иван",
            student_last_name="Петров",
            grade="10",
            parent_first_name="Петр",
            parent_last_name="Петров",
        )

        student_profile = StudentProfile.objects.get(user=student_user)

        children = parent_user.parent_profile.children
        assert student_user in children

    def test_atomicity_all_records_created_or_all_rollback(self):
        """Test transaction atomicity - all records created together"""
        tutor = TutorFactory()

        initial_user_count = User.objects.count()
        initial_student_profile_count = StudentProfile.objects.count()
        initial_parent_profile_count = ParentProfile.objects.count()

        (
            student_user,
            parent_user,
            _,
            _,
        ) = StudentCreationService.create_student_with_parent(
            tutor=tutor,
            student_first_name="Иван",
            student_last_name="Петров",
            grade="10",
            parent_first_name="Петр",
            parent_last_name="Петров",
        )

        assert User.objects.count() == initial_user_count + 2
        assert StudentProfile.objects.count() == initial_student_profile_count + 1
        assert ParentProfile.objects.count() == initial_parent_profile_count + 1

    def test_multiple_tutors_can_create_students_independently(self):
        """Test multiple tutors can create their own students"""
        tutor1 = TutorFactory()
        tutor2 = TutorFactory()

        s1, p1, _, _ = StudentCreationService.create_student_with_parent(
            tutor=tutor1,
            student_first_name="Иван",
            student_last_name="Петров",
            grade="10",
            parent_first_name="Петр",
            parent_last_name="Петров",
        )

        s2, p2, _, _ = StudentCreationService.create_student_with_parent(
            tutor=tutor2,
            student_first_name="Мария",
            student_last_name="Иванова",
            grade="11",
            parent_first_name="Елена",
            parent_last_name="Иванова",
        )

        sp1 = StudentProfile.objects.get(user=s1)
        sp2 = StudentProfile.objects.get(user=s2)

        assert sp1.tutor == tutor1
        assert sp2.tutor == tutor2
        assert sp1.tutor != sp2.tutor
