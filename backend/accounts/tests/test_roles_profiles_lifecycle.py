"""
Comprehensive test suite for profile lifecycle and OneToOne relationships.

Tests verify:
- Automatic profile creation on user creation by role
- OneToOne relationship integrity
- Foreign key validations (tutor, parent)
- Cascade delete behavior
- Profile updates and persistence
"""
import pytest
from django.db import IntegrityError
from django.core.exceptions import ValidationError

from accounts.models import (
    User,
    StudentProfile,
    TeacherProfile,
    TutorProfile,
    ParentProfile,
)
from accounts.factories import (
    UserFactory,
    StudentFactory,
    TeacherFactory,
    TutorFactory,
    ParentFactory,
    AdminFactory,
)


@pytest.mark.django_db
class TestStudentProfileLifecycle:
    """Test StudentProfile creation, update, and deletion lifecycle"""

    def test_student_profile_auto_created_on_user_creation(self):
        """StudentProfile should be auto-created when User with role=student is created"""
        student = StudentFactory(email="student_profile@test.com", username="student_profile")

        assert student.role == User.Role.STUDENT
        assert hasattr(student, "student_profile")
        assert StudentProfile.objects.filter(user=student).exists()

    def test_student_profile_accessible_via_relation(self):
        """StudentProfile should be accessible via user.student_profile"""
        student = StudentFactory(username="student_rel_test", email="student_rel@test.com")

        profile = student.student_profile
        assert profile.user.id == student.id
        assert profile.user.email == student.email

    def test_student_profile_can_be_updated(self):
        """StudentProfile fields can be updated and persisted"""
        student = StudentFactory()
        profile = student.student_profile

        profile.grade = 10
        profile.goal = "Improve math skills"
        profile.progress_percentage = 45
        profile.total_points = 150
        profile.save()

        profile.refresh_from_db()
        assert profile.grade == 10
        assert profile.goal == "Improve math skills"
        assert profile.progress_percentage == 45
        assert profile.total_points == 150

    def test_student_profile_default_values(self):
        """StudentProfile should have sensible default values"""
        student = StudentFactory()
        profile = student.student_profile

        assert profile.grade is None
        assert profile.goal == ""
        assert profile.tutor is None
        assert profile.parent is None
        assert profile.progress_percentage == 0
        assert profile.streak_days == 0
        assert profile.total_points == 0
        assert profile.accuracy_percentage == 0

    def test_student_profile_oneto_one_uniqueness(self):
        """Only one StudentProfile per Student (OneToOne constraint)"""
        student = StudentFactory()
        existing_profile = student.student_profile

        with pytest.raises(IntegrityError):
            StudentProfile.objects.create(user=student)

    def test_student_user_deleted_cascades_profile_delete(self):
        """Deleting User should cascade delete StudentProfile"""
        student = StudentFactory()
        profile_id = student.student_profile.id

        student.delete()

        assert not StudentProfile.objects.filter(id=profile_id).exists()
        assert not User.objects.filter(role=User.Role.STUDENT, email=student.email).exists()

    def test_student_profile_deleted_cascades_user_delete(self):
        """Deleting StudentProfile also deletes User (cascade signal behavior)"""
        student = StudentFactory()
        student_id = student.id
        student_email = student.email

        student.student_profile.delete()

        # Note: There's a signal that cascades delete User when StudentProfile is deleted
        assert not User.objects.filter(id=student_id, email=student_email).exists()
        assert not StudentProfile.objects.filter(user_id=student_id).exists()

    def test_student_profile_telegram_field_optional(self):
        """StudentProfile telegram fields are optional"""
        student = StudentFactory()
        profile = student.student_profile

        assert profile.telegram == ""
        assert profile.telegram_id == ""

        profile.telegram = "@mystudent"
        profile.telegram_id = "123456789"
        profile.save()

        profile.refresh_from_db()
        assert profile.telegram == "@mystudent"
        assert profile.telegram_id == "123456789"


@pytest.mark.django_db
class TestTeacherProfileLifecycle:
    """Test TeacherProfile creation, update, and deletion lifecycle"""

    def test_teacher_profile_auto_created_on_user_creation(self):
        """TeacherProfile should be auto-created when User with role=teacher is created"""
        teacher = TeacherFactory(email="teacher_profile@test.com", username="teacher_profile")

        assert teacher.role == User.Role.TEACHER
        assert hasattr(teacher, "teacher_profile")
        assert TeacherProfile.objects.filter(user=teacher).exists()

    def test_teacher_profile_accessible_via_relation(self):
        """TeacherProfile should be accessible via user.teacher_profile"""
        teacher = TeacherFactory()

        profile = teacher.teacher_profile
        assert profile.user.id == teacher.id
        assert profile.user.email == teacher.email

    def test_teacher_profile_can_be_updated(self):
        """TeacherProfile fields can be updated and persisted"""
        teacher = TeacherFactory()
        profile = teacher.teacher_profile

        profile.subject = "Mathematics"
        profile.experience_years = 10
        profile.bio = "Experienced math teacher"
        profile.save()

        profile.refresh_from_db()
        assert profile.subject == "Mathematics"
        assert profile.experience_years == 10
        assert profile.bio == "Experienced math teacher"

    def test_teacher_profile_default_values(self):
        """TeacherProfile should have sensible default values"""
        teacher = TeacherFactory()
        profile = teacher.teacher_profile

        assert profile.subject == ""
        assert profile.experience_years == 0
        assert profile.bio == ""
        assert profile.telegram == ""
        assert profile.telegram_id == ""

    def test_teacher_profile_oneto_one_uniqueness(self):
        """Only one TeacherProfile per Teacher (OneToOne constraint)"""
        teacher = TeacherFactory()

        with pytest.raises(IntegrityError):
            TeacherProfile.objects.create(user=teacher)

    def test_teacher_user_deleted_cascades_profile_delete(self):
        """Deleting User should cascade delete TeacherProfile"""
        teacher = TeacherFactory()
        profile_id = teacher.teacher_profile.id

        teacher.delete()

        assert not TeacherProfile.objects.filter(id=profile_id).exists()

    def test_teacher_profile_deleted_user_remains(self):
        """Deleting TeacherProfile should NOT delete User"""
        teacher = TeacherFactory()
        teacher_id = teacher.id

        teacher.teacher_profile.delete()

        assert User.objects.filter(id=teacher_id).exists()
        assert not TeacherProfile.objects.filter(user_id=teacher_id).exists()


@pytest.mark.django_db
class TestTutorProfileLifecycle:
    """Test TutorProfile creation, update, and deletion lifecycle"""

    def test_tutor_profile_auto_created_on_user_creation(self):
        """TutorProfile should be auto-created when User with role=tutor is created"""
        tutor = TutorFactory(email="tutor_profile@test.com", username="tutor_profile")

        assert tutor.role == User.Role.TUTOR
        assert hasattr(tutor, "tutor_profile")
        assert TutorProfile.objects.filter(user=tutor).exists()

    def test_tutor_profile_accessible_via_relation(self):
        """TutorProfile should be accessible via user.tutor_profile"""
        tutor = TutorFactory(username="tutor_rel_test", email="tutor_rel@test.com")

        profile = tutor.tutor_profile
        assert profile.user.id == tutor.id
        assert profile.user.email == tutor.email

    def test_tutor_profile_can_be_updated(self):
        """TutorProfile fields can be updated and persisted"""
        tutor = TutorFactory(username="tutor_upd_test", email="tutor_upd@test.com")
        profile = tutor.tutor_profile

        profile.specialization = "Advanced Mathematics"
        profile.experience_years = 8
        profile.bio = "Expert tutor in math"
        profile.save()

        profile.refresh_from_db()
        assert profile.specialization == "Advanced Mathematics"
        assert profile.experience_years == 8
        assert profile.bio == "Expert tutor in math"

    def test_tutor_profile_default_values(self):
        """TutorProfile should have sensible default values"""
        tutor = TutorFactory()
        profile = tutor.tutor_profile

        assert profile.specialization == ""
        assert profile.experience_years == 0
        assert profile.bio == ""
        assert profile.telegram == ""
        assert profile.telegram_id == ""

    def test_tutor_profile_oneto_one_uniqueness(self):
        """Only one TutorProfile per Tutor (OneToOne constraint)"""
        tutor = TutorFactory()

        with pytest.raises(IntegrityError):
            TutorProfile.objects.create(user=tutor)

    def test_tutor_user_deleted_cascades_profile_delete(self):
        """Deleting User should cascade delete TutorProfile"""
        tutor = TutorFactory()
        profile_id = tutor.tutor_profile.id

        tutor.delete()

        assert not TutorProfile.objects.filter(id=profile_id).exists()

    def test_tutor_profile_deleted_user_remains(self):
        """Deleting TutorProfile should NOT delete User"""
        tutor = TutorFactory()
        tutor_id = tutor.id

        tutor.tutor_profile.delete()

        assert User.objects.filter(id=tutor_id).exists()
        assert not TutorProfile.objects.filter(user_id=tutor_id).exists()


@pytest.mark.django_db
class TestParentProfileLifecycle:
    """Test ParentProfile creation, update, and deletion lifecycle"""

    def test_parent_profile_auto_created_on_user_creation(self):
        """ParentProfile should be auto-created when User with role=parent is created"""
        parent = ParentFactory(email="parent_profile@test.com", username="parent_profile")

        assert parent.role == User.Role.PARENT
        assert hasattr(parent, "parent_profile")
        assert ParentProfile.objects.filter(user=parent).exists()

    def test_parent_profile_accessible_via_relation(self):
        """ParentProfile should be accessible via user.parent_profile"""
        parent = ParentFactory()

        profile = parent.parent_profile
        assert profile.user.id == parent.id
        assert profile.user.email == parent.email

    def test_parent_profile_can_be_updated(self):
        """ParentProfile fields can be updated and persisted"""
        parent = ParentFactory()
        profile = parent.parent_profile

        profile.telegram = "@myparent"
        profile.telegram_id = "987654321"
        profile.save()

        profile.refresh_from_db()
        assert profile.telegram == "@myparent"
        assert profile.telegram_id == "987654321"

    def test_parent_profile_default_values(self):
        """ParentProfile should have sensible default values"""
        parent = ParentFactory()
        profile = parent.parent_profile

        assert profile.telegram == ""
        assert profile.telegram_id == ""

    def test_parent_profile_oneto_one_uniqueness(self):
        """Only one ParentProfile per Parent (OneToOne constraint)"""
        parent = ParentFactory()

        with pytest.raises(IntegrityError):
            ParentProfile.objects.create(user=parent)

    def test_parent_user_deleted_cascades_profile_delete(self):
        """Deleting User should cascade delete ParentProfile"""
        parent = ParentFactory()
        profile_id = parent.parent_profile.id

        parent.delete()

        assert not ParentProfile.objects.filter(id=profile_id).exists()

    def test_parent_profile_deleted_user_remains(self):
        """Deleting ParentProfile should NOT delete User"""
        parent = ParentFactory()
        parent_id = parent.id

        parent.parent_profile.delete()

        assert User.objects.filter(id=parent_id).exists()
        assert not ParentProfile.objects.filter(user_id=parent_id).exists()

    def test_parent_children_property_returns_students(self):
        """ParentProfile.children should return related students"""
        parent = ParentFactory()
        student1 = StudentFactory()
        student2 = StudentFactory()

        student1.student_profile.parent = parent
        student1.student_profile.save()

        student2.student_profile.parent = parent
        student2.student_profile.save()

        children = parent.parent_profile.children
        assert children.count() == 2
        assert student1 in children
        assert student2 in children


@pytest.mark.django_db
class TestAdminProfileNonCreation:
    """Test that AdminProfile is NOT created for admin users"""

    def test_admin_has_no_profile(self):
        """Admin user should NOT have any profile created"""
        admin = AdminFactory(email="admin_noprofile@test.com", username="admin_noprofile")

        assert admin.role == User.Role.ADMIN
        assert not hasattr(admin, "admin_profile")

    def test_admin_student_profile_not_created(self):
        """StudentProfile should not be created for admin"""
        admin = AdminFactory()

        assert not StudentProfile.objects.filter(user=admin).exists()

    def test_admin_teacher_profile_not_created(self):
        """TeacherProfile should not be created for admin"""
        admin = AdminFactory()

        assert not TeacherProfile.objects.filter(user=admin).exists()

    def test_admin_tutor_profile_not_created(self):
        """TutorProfile should not be created for admin"""
        admin = AdminFactory()

        assert not TutorProfile.objects.filter(user=admin).exists()

    def test_admin_parent_profile_not_created(self):
        """ParentProfile should not be created for admin"""
        admin = AdminFactory()

        assert not ParentProfile.objects.filter(user=admin).exists()

    def test_only_admin_role_has_no_profile(self):
        """Only ADMIN role should not have profile; all others should"""
        student = StudentFactory()
        teacher = TeacherFactory()
        tutor = TutorFactory()
        parent = ParentFactory()
        admin = AdminFactory()

        assert StudentProfile.objects.filter(user=student).exists()
        assert TeacherProfile.objects.filter(user=teacher).exists()
        assert TutorProfile.objects.filter(user=tutor).exists()
        assert ParentProfile.objects.filter(user=parent).exists()

        assert not StudentProfile.objects.filter(user=admin).exists()
        assert not TeacherProfile.objects.filter(user=admin).exists()
        assert not TutorProfile.objects.filter(user=admin).exists()
        assert not ParentProfile.objects.filter(user=admin).exists()


@pytest.mark.django_db
class TestProfileForeignKeys:
    """Test FK relationships in profiles (tutor, parent)"""

    def test_student_profile_tutor_fk_points_to_tutor_user(self):
        """StudentProfile.tutor should reference User with role=tutor"""
        student = StudentFactory()
        tutor = TutorFactory()

        student.student_profile.tutor = tutor
        student.student_profile.full_clean()
        student.student_profile.save()

        profile = StudentProfile.objects.get(user=student)
        assert profile.tutor.id == tutor.id
        assert profile.tutor.role == User.Role.TUTOR

    def test_student_profile_tutor_validation_rejects_non_tutor(self):
        """StudentProfile.tutor validation should reject User with non-tutor role"""
        student = StudentFactory()
        teacher = TeacherFactory()

        student.student_profile.tutor = teacher
        with pytest.raises(ValidationError):
            student.student_profile.full_clean()

    def test_student_profile_tutor_validation_rejects_inactive_tutor(self):
        """StudentProfile.tutor validation should reject inactive tutor"""
        student = StudentFactory()
        tutor = TutorFactory(
            username="tutor_inactive_test", email="tutor_inactive@test.com", is_active=True
        )
        tutor.is_active = False
        tutor.save()

        student.student_profile.tutor = tutor
        with pytest.raises(ValidationError):
            student.student_profile.full_clean()

    def test_student_profile_tutor_can_be_set_to_none(self):
        """StudentProfile.tutor can be set to None"""
        student = StudentFactory()
        tutor = TutorFactory(username="tutor_none_test", email="tutor_none@test.com")

        student.student_profile.tutor = tutor
        student.student_profile.save()

        student.student_profile.tutor = None
        student.student_profile.save()

        student.student_profile.refresh_from_db()
        assert student.student_profile.tutor is None

    def test_student_profile_parent_fk_points_to_parent_user(self):
        """StudentProfile.parent should reference User with role=parent"""
        student = StudentFactory()
        parent = ParentFactory()

        student.student_profile.parent = parent
        student.student_profile.full_clean()
        student.student_profile.save()

        profile = StudentProfile.objects.get(user=student)
        assert profile.parent.id == parent.id
        assert profile.parent.role == User.Role.PARENT

    def test_student_profile_parent_validation_rejects_non_parent(self):
        """StudentProfile.parent validation should reject User with non-parent role"""
        student = StudentFactory()
        teacher = TeacherFactory()

        student.student_profile.parent = teacher
        with pytest.raises(ValidationError):
            student.student_profile.full_clean()

    def test_student_profile_parent_validation_rejects_inactive_parent(self):
        """StudentProfile.parent validation should reject inactive parent"""
        student = StudentFactory()
        parent = ParentFactory(is_active=True)
        parent.is_active = False
        parent.save()

        student.student_profile.parent = parent
        with pytest.raises(ValidationError):
            student.student_profile.full_clean()

    def test_student_profile_parent_can_be_set_to_none(self):
        """StudentProfile.parent can be set to None"""
        student = StudentFactory()
        parent = ParentFactory()

        student.student_profile.parent = parent
        student.student_profile.save()

        student.student_profile.parent = None
        student.student_profile.save()

        student.student_profile.refresh_from_db()
        assert student.student_profile.parent is None

    def test_student_profile_both_tutor_and_parent_set(self):
        """StudentProfile can have both tutor and parent set simultaneously"""
        student = StudentFactory()
        tutor = TutorFactory(username="tutor_both_test", email="tutor_both@test.com")
        parent = ParentFactory(username="parent_both_test", email="parent_both@test.com")

        student.student_profile.tutor = tutor
        student.student_profile.parent = parent
        student.student_profile.full_clean()
        student.student_profile.save()

        profile = StudentProfile.objects.get(user=student)
        assert profile.tutor.id == tutor.id
        assert profile.parent.id == parent.id

    def test_tutor_related_name_shows_tutored_students(self):
        """Tutor.tutored_students should return related students"""
        tutor = TutorFactory(username="tutor_rel_students", email="tutor_rel_students@test.com")
        student1 = StudentFactory(username="student_rel1", email="student_rel1@test.com")
        student2 = StudentFactory(username="student_rel2", email="student_rel2@test.com")

        student1.student_profile.tutor = tutor
        student1.student_profile.save()

        student2.student_profile.tutor = tutor
        student2.student_profile.save()

        tutored_profiles = StudentProfile.objects.filter(tutor=tutor)
        assert tutored_profiles.count() == 2
        assert student1.student_profile in tutored_profiles
        assert student2.student_profile in tutored_profiles

    def test_parent_related_name_shows_children(self):
        """Parent.children_students should return related students"""
        parent = ParentFactory()
        student1 = StudentFactory()
        student2 = StudentFactory()

        student1.student_profile.parent = parent
        student1.student_profile.save()

        student2.student_profile.parent = parent
        student2.student_profile.save()

        children = parent.children_students.all()
        assert children.count() == 2


@pytest.mark.django_db
class TestProfileCascadeDelete:
    """Test cascade delete behavior with related objects"""

    def test_student_profile_deletion_cascades_to_related_enrollments(self):
        """StudentProfile deletion should cascade delete enrollments"""
        try:
            from materials.models import SubjectEnrollment, Subject
        except ImportError:
            pytest.skip("Materials app not available")

        student = StudentFactory()
        teacher = TeacherFactory(username="teacher_cascade_test", email="teacher_cascade@test.com")
        subject = Subject.objects.create(name="Math")
        enrollment = SubjectEnrollment.objects.create(
            student=student, subject=subject, teacher=teacher
        )

        enrollment_id = enrollment.id
        student.student_profile.delete()

        assert not SubjectEnrollment.objects.filter(id=enrollment_id).exists()

    def test_user_deletion_cascades_through_profile(self):
        """User deletion cascades to delete profile (unless blocked by other constraints)"""
        student = StudentFactory()

        profile_id = student.student_profile.id
        student_id = student.id

        student.delete()

        assert not StudentProfile.objects.filter(id=profile_id).exists()
        assert not User.objects.filter(id=student_id).exists()

    def test_profile_set_null_on_parent_deletion(self):
        """StudentProfile.parent should be set to NULL when parent is deleted"""
        student = StudentFactory()
        parent = ParentFactory()

        student.student_profile.parent = parent
        student.student_profile.save()

        parent_id = parent.id
        parent.delete()

        student.student_profile.refresh_from_db()
        assert student.student_profile.parent is None
        assert not User.objects.filter(id=parent_id).exists()

    def test_profile_set_null_on_tutor_deletion(self):
        """StudentProfile.tutor should be set to NULL when tutor is deleted"""
        student = StudentFactory()
        tutor = TutorFactory()

        student.student_profile.tutor = tutor
        student.student_profile.save()

        tutor_id = tutor.id
        tutor.delete()

        student.student_profile.refresh_from_db()
        assert student.student_profile.tutor is None
        assert not User.objects.filter(id=tutor_id).exists()

    def test_multiple_students_with_same_tutor_tutor_deletion(self):
        """When tutor is deleted, all students' tutor FK should be set to NULL"""
        tutor = TutorFactory()
        student1 = StudentFactory()
        student2 = StudentFactory()

        student1.student_profile.tutor = tutor
        student1.student_profile.save()

        student2.student_profile.tutor = tutor
        student2.student_profile.save()

        tutor.delete()

        student1.student_profile.refresh_from_db()
        student2.student_profile.refresh_from_db()

        assert student1.student_profile.tutor is None
        assert student2.student_profile.tutor is None

    def test_multiple_students_with_same_parent_parent_deletion(self):
        """When parent is deleted, all students' parent FK should be set to NULL"""
        parent = ParentFactory()
        student1 = StudentFactory()
        student2 = StudentFactory()

        student1.student_profile.parent = parent
        student1.student_profile.save()

        student2.student_profile.parent = parent
        student2.student_profile.save()

        parent.delete()

        student1.student_profile.refresh_from_db()
        student2.student_profile.refresh_from_db()

        assert student1.student_profile.parent is None
        assert student2.student_profile.parent is None


@pytest.mark.django_db
class TestProfileUpdatesPersistence:
    """Test that profile updates are properly persisted"""

    def test_student_profile_all_fields_persist(self):
        """All StudentProfile fields should persist after save"""
        student = StudentFactory()
        profile = student.student_profile

        tutor = TutorFactory()
        parent = ParentFactory()

        profile.grade = 11
        profile.goal = "Master calculus"
        profile.tutor = tutor
        profile.parent = parent
        profile.progress_percentage = 75
        profile.streak_days = 30
        profile.total_points = 5000
        profile.accuracy_percentage = 92
        profile.telegram = "@student123"
        profile.telegram_id = "111222333"
        profile.save()

        profile.refresh_from_db()

        assert profile.grade == 11
        assert profile.goal == "Master calculus"
        assert profile.tutor.id == tutor.id
        assert profile.parent.id == parent.id
        assert profile.progress_percentage == 75
        assert profile.streak_days == 30
        assert profile.total_points == 5000
        assert profile.accuracy_percentage == 92
        assert profile.telegram == "@student123"
        assert profile.telegram_id == "111222333"

    def test_teacher_profile_all_fields_persist(self):
        """All TeacherProfile fields should persist after save"""
        teacher = TeacherFactory()
        profile = teacher.teacher_profile

        profile.subject = "Physics"
        profile.experience_years = 15
        profile.bio = "Expert physicist with PhD"
        profile.telegram = "@prof_physics"
        profile.telegram_id = "444555666"
        profile.save()

        profile.refresh_from_db()

        assert profile.subject == "Physics"
        assert profile.experience_years == 15
        assert profile.bio == "Expert physicist with PhD"
        assert profile.telegram == "@prof_physics"
        assert profile.telegram_id == "444555666"

    def test_tutor_profile_all_fields_persist(self):
        """All TutorProfile fields should persist after save"""
        tutor = TutorFactory()
        profile = tutor.tutor_profile

        profile.specialization = "Advanced English"
        profile.experience_years = 12
        profile.bio = "TOEFL preparation specialist"
        profile.telegram = "@english_tutor"
        profile.telegram_id = "777888999"
        profile.save()

        profile.refresh_from_db()

        assert profile.specialization == "Advanced English"
        assert profile.experience_years == 12
        assert profile.bio == "TOEFL preparation specialist"
        assert profile.telegram == "@english_tutor"
        assert profile.telegram_id == "777888999"

    def test_parent_profile_all_fields_persist(self):
        """All ParentProfile fields should persist after save"""
        parent = ParentFactory()
        profile = parent.parent_profile

        profile.telegram = "@parent_contact"
        profile.telegram_id = "000111222"
        profile.save()

        profile.refresh_from_db()

        assert profile.telegram == "@parent_contact"
        assert profile.telegram_id == "000111222"

    def test_multiple_profile_updates_independently(self):
        """Multiple profiles should be updatable independently"""
        student1 = StudentFactory()
        student2 = StudentFactory()

        student1.student_profile.grade = 9
        student1.student_profile.save()

        student2.student_profile.grade = 12
        student2.student_profile.save()

        student1.student_profile.refresh_from_db()
        student2.student_profile.refresh_from_db()

        assert student1.student_profile.grade == 9
        assert student2.student_profile.grade == 12

    def test_profile_updates_do_not_affect_user(self):
        """Updating profile should not affect User data"""
        student = StudentFactory(first_name="John", last_name="Doe")
        original_name = student.get_full_name()

        student.student_profile.grade = 10
        student.student_profile.save()

        student.refresh_from_db()
        assert student.get_full_name() == original_name
        assert student.student_profile.grade == 10


@pytest.mark.django_db
class TestProfileDatabaseIntegrity:
    """Test database-level constraints and integrity"""

    def test_student_profile_user_fk_required(self):
        """StudentProfile.user is required (no NULL allowed)"""
        with pytest.raises(IntegrityError):
            StudentProfile.objects.create(user=None)

    def test_teacher_profile_user_fk_required(self):
        """TeacherProfile.user is required (no NULL allowed)"""
        with pytest.raises(IntegrityError):
            TeacherProfile.objects.create(user=None)

    def test_tutor_profile_user_fk_required(self):
        """TutorProfile.user is required (no NULL allowed)"""
        with pytest.raises(IntegrityError):
            TutorProfile.objects.create(user=None)

    def test_parent_profile_user_fk_required(self):
        """ParentProfile.user is required (no NULL allowed)"""
        with pytest.raises(IntegrityError):
            ParentProfile.objects.create(user=None)

    def test_student_profile_tutor_can_be_null(self):
        """StudentProfile.tutor allows NULL"""
        student = StudentFactory()
        profile = student.student_profile

        assert profile.tutor is None
        profile.save()
        profile.refresh_from_db()
        assert profile.tutor is None

    def test_student_profile_parent_can_be_null(self):
        """StudentProfile.parent allows NULL"""
        student = StudentFactory()
        profile = student.student_profile

        assert profile.parent is None
        profile.save()
        profile.refresh_from_db()
        assert profile.parent is None

    def test_progress_percentage_bounds(self):
        """StudentProfile.progress_percentage should have max value validation"""
        student = StudentFactory()
        profile = student.student_profile

        profile.progress_percentage = 101
        with pytest.raises(ValidationError):
            profile.full_clean()

    def test_accuracy_percentage_bounds(self):
        """StudentProfile.accuracy_percentage should have max value validation"""
        student = StudentFactory()
        profile = student.student_profile

        profile.accuracy_percentage = 101
        with pytest.raises(ValidationError):
            profile.full_clean()

    def test_grade_choices_validation(self):
        """StudentProfile.grade should only allow valid grades (1-12)"""
        student = StudentFactory()
        profile = student.student_profile

        profile.grade = 0
        with pytest.raises(ValidationError):
            profile.full_clean()

        profile.grade = 13
        with pytest.raises(ValidationError):
            profile.full_clean()

        profile.grade = 6
        profile.full_clean()

    def test_goal_max_length_validation(self):
        """StudentProfile.goal should respect max_length=1000"""
        student = StudentFactory()
        profile = student.student_profile

        long_goal = "x" * 1001
        profile.goal = long_goal
        with pytest.raises(ValidationError):
            profile.full_clean()

        profile.goal = "x" * 1000
        profile.full_clean()


@pytest.mark.django_db
class TestProfileRoleChangeBehavior:
    """Test profile behavior when user role is changed"""

    def test_changing_role_from_student_does_not_delete_profile(self):
        """Changing user role from student should keep profile"""
        student = StudentFactory()
        profile_id = student.student_profile.id

        student.role = User.Role.TEACHER
        student.save()

        assert StudentProfile.objects.filter(id=profile_id).exists()
        assert student.student_profile.user.role == User.Role.TEACHER

    def test_changing_role_to_admin_does_not_create_admin_profile(self):
        """Changing user role to admin should not create AdminProfile"""
        student = StudentFactory()

        student.role = User.Role.ADMIN
        student.save()

        assert student.role == User.Role.ADMIN
        assert not hasattr(student, "admin_profile")

    def test_role_change_does_not_affect_profile_fields(self):
        """Changing role should not affect profile field values"""
        student = StudentFactory()
        profile = student.student_profile

        profile.grade = 10
        profile.goal = "Math mastery"
        profile.save()

        student.role = User.Role.TEACHER
        student.save()

        profile.refresh_from_db()
        assert profile.grade == 10
        assert profile.goal == "Math mastery"


@pytest.mark.django_db
class TestProfileQueryPerformance:
    """Test efficient profile queries"""

    def test_select_related_profile_user(self):
        """Profile queries should be optimizable with select_related"""
        student = StudentFactory()

        query = StudentProfile.objects.select_related("user")
        profile = query.get(user=student)

        assert profile.user.email == student.email

    def test_prefetch_related_students_tutor(self):
        """Tutor related students should be queryable with prefetch"""
        tutor = TutorFactory()
        student = StudentFactory()
        student.student_profile.tutor = tutor
        student.student_profile.save()

        tutor_with_students = User.objects.prefetch_related("tutored_students").get(id=tutor.id)
        students = list(tutor_with_students.tutored_students.all())

        assert len(students) == 1

    def test_filter_profiles_by_tutor(self):
        """Filter StudentProfile by tutor"""
        tutor = TutorFactory()
        student1 = StudentFactory()
        student2 = StudentFactory()

        student1.student_profile.tutor = tutor
        student1.student_profile.save()

        profiles = StudentProfile.objects.filter(tutor=tutor)
        assert profiles.count() == 1
        assert profiles.first().user == student1

    def test_filter_profiles_by_parent(self):
        """Filter StudentProfile by parent"""
        parent = ParentFactory()
        student1 = StudentFactory()
        student2 = StudentFactory()

        student1.student_profile.parent = parent
        student1.student_profile.save()

        profiles = StudentProfile.objects.filter(parent=parent)
        assert profiles.count() == 1
        assert profiles.first().user == student1


@pytest.mark.django_db
class TestProfileStringRepresentations:
    """Test string representations of profiles"""

    def test_student_profile_str(self):
        """StudentProfile __str__ should show meaningful info"""
        student = StudentFactory(first_name="John", last_name="Doe")
        profile = student.student_profile

        assert "Профиль студента" in str(profile)
        assert "John Doe" in str(profile)

    def test_teacher_profile_str(self):
        """TeacherProfile __str__ should show meaningful info"""
        teacher = TeacherFactory(first_name="Jane", last_name="Smith")
        profile = teacher.teacher_profile

        assert "Профиль преподавателя" in str(profile)
        assert "Jane Smith" in str(profile)

    def test_tutor_profile_str(self):
        """TutorProfile __str__ should show meaningful info"""
        tutor = TutorFactory(first_name="Bob", last_name="Johnson")
        profile = tutor.tutor_profile

        assert "Профиль тьютора" in str(profile)
        assert "Bob Johnson" in str(profile)

    def test_parent_profile_str(self):
        """ParentProfile __str__ should show meaningful info"""
        parent = ParentFactory(first_name="Alice", last_name="Williams")
        profile = parent.parent_profile

        assert "Профиль родителя" in str(profile)
        assert "Alice Williams" in str(profile)
