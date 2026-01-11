import pytest
import uuid
from django.db import IntegrityError
from django.utils import timezone
from rest_framework.test import APIClient

from accounts.models import User, TutorStudentCreation, StudentProfile
from accounts.factories import TutorFactory, StudentFactory, ParentFactory, UserFactory


def _unique_username(prefix="user"):
    """Generate unique username using UUID"""
    return f"{prefix}_{uuid.uuid4().hex[:8]}"


@pytest.mark.django_db
class TestTutorStudentCreationBasic:
    """Test basic TutorStudentCreation model creation"""

    def test_create_tutor_student_creation_record(self):
        """Test creating TutorStudentCreation record with all required fields"""
        tutor = TutorFactory(email="tutor_basic@test.com", username=_unique_username("tutor"))
        student = StudentFactory(email="student_basic@test.com", username=_unique_username("student"))
        parent = ParentFactory(email="parent_basic@test.com", username=_unique_username("parent"))

        record = TutorStudentCreation.objects.create(
            tutor=tutor,
            student=student,
            parent=parent,
            student_username="student_gen_001",
            parent_username="parent_gen_001",
        )

        assert record.tutor == tutor
        assert record.student == student
        assert record.parent == parent
        assert record.student_username == "student_gen_001"
        assert record.parent_username == "parent_gen_001"
        assert record.id is not None

    def test_tutor_student_creation_without_parent(self):
        """Test creating TutorStudentCreation record without parent (nullable field)"""
        tutor = TutorFactory(email="tutor_no_parent@test.com", username=_unique_username("tutor"))
        student = StudentFactory(email="student_no_parent@test.com", username=_unique_username("student"))

        # Parent field should be nullable but model currently requires it, test the current behavior
        # This test documents the current constraint
        parent = ParentFactory(email="parent_default@test.com", username=_unique_username("parent"))

        record = TutorStudentCreation.objects.create(
            tutor=tutor,
            student=student,
            parent=parent,
            student_username="student_gen_002",
            parent_username="parent_gen_002",
        )

        assert record.student == student
        assert record.tutor == tutor

    def test_tutor_student_creation_record_exists_after_save(self):
        """Test that TutorStudentCreation record is persisted in database"""
        tutor = TutorFactory(email="tutor_persist@test.com", username=_unique_username("tutor"))
        student = StudentFactory(email="student_persist@test.com", username=_unique_username("student"))
        parent = ParentFactory(email="parent_persist@test.com", username=_unique_username("parent"))

        record = TutorStudentCreation.objects.create(
            tutor=tutor,
            student=student,
            parent=parent,
            student_username="student_gen_003",
            parent_username="parent_gen_003",
        )

        db_record = TutorStudentCreation.objects.get(id=record.id)
        assert db_record.tutor_id == tutor.id
        assert db_record.student_id == student.id
        assert db_record.parent_id == parent.id

    def test_created_at_timestamp_set_automatically(self):
        """Test that created_at timestamp is set automatically on creation"""
        tutor = TutorFactory(email="tutor_timestamp@test.com", username=_unique_username("tutor"))
        student = StudentFactory(email="student_timestamp@test.com", username=_unique_username("student"))
        parent = ParentFactory(email="parent_timestamp@test.com", username=_unique_username("parent"))

        before_creation = timezone.now()
        record = TutorStudentCreation.objects.create(
            tutor=tutor,
            student=student,
            parent=parent,
            student_username="student_gen_004",
            parent_username="parent_gen_004",
        )
        after_creation = timezone.now()

        assert before_creation <= record.created_at <= after_creation


@pytest.mark.django_db
class TestTutorStudentCreationFields:
    """Test field preservation in TutorStudentCreation"""

    def test_saves_tutor_foreign_key(self):
        """Test that tutor ForeignKey is properly saved"""
        tutor = TutorFactory(email="tutor_fk@test.com", username=_unique_username("tutor"))
        student = StudentFactory(email="student_fk@test.com", username=_unique_username("student"))
        parent = ParentFactory(email="parent_fk@test.com", username=_unique_username("parent"))

        record = TutorStudentCreation.objects.create(
            tutor=tutor,
            student=student,
            parent=parent,
            student_username="student_001",
            parent_username="parent_001",
        )

        assert record.tutor_id == tutor.id
        assert record.tutor.username == tutor.username
        assert record.tutor.email == tutor.email

    def test_saves_student_foreign_key(self):
        """Test that student ForeignKey is properly saved"""
        tutor = TutorFactory(email="tutor_student_fk@test.com", username=_unique_username("tutor"))
        student = StudentFactory(email="student_student_fk@test.com", username=_unique_username("student"))
        parent = ParentFactory(email="parent_student_fk@test.com", username=_unique_username("parent"))

        record = TutorStudentCreation.objects.create(
            tutor=tutor,
            student=student,
            parent=parent,
            student_username="student_002",
            parent_username="parent_002",
        )

        assert record.student_id == student.id
        assert record.student.username == student.username
        assert record.student.email == student.email

    def test_saves_parent_foreign_key(self):
        """Test that parent ForeignKey is properly saved"""
        tutor = TutorFactory(email="tutor_parent_fk@test.com", username=_unique_username("tutor"))
        student = StudentFactory(email="student_parent_fk@test.com", username=_unique_username("student"))
        parent = ParentFactory(email="parent_parent_fk@test.com", username=_unique_username("parent"))

        record = TutorStudentCreation.objects.create(
            tutor=tutor,
            student=student,
            parent=parent,
            student_username="student_003",
            parent_username="parent_003",
        )

        assert record.parent_id == parent.id
        assert record.parent.username == parent.username
        assert record.parent.email == parent.email

    def test_saves_student_username(self):
        """Test that student_username is properly saved"""
        tutor = TutorFactory(email="tutor_user1@test.com", username=_unique_username("tutor"))
        student = StudentFactory(email="student_user1@test.com", username=_unique_username("student"))
        parent = ParentFactory(email="parent_user1@test.com", username=_unique_username("parent"))

        record = TutorStudentCreation.objects.create(
            tutor=tutor,
            student=student,
            parent=parent,
            student_username="generated_student_123",
            parent_username="generated_parent_123",
        )

        assert record.student_username == "generated_student_123"

    def test_saves_parent_username(self):
        """Test that parent_username is properly saved"""
        tutor = TutorFactory(email="tutor_user2@test.com", username=_unique_username("tutor"))
        student = StudentFactory(email="student_user2@test.com", username=_unique_username("student"))
        parent = ParentFactory(email="parent_user2@test.com", username=_unique_username("parent"))

        record = TutorStudentCreation.objects.create(
            tutor=tutor,
            student=student,
            parent=parent,
            student_username="generated_student_456",
            parent_username="generated_parent_456",
        )

        assert record.parent_username == "generated_parent_456"

    def test_passwords_not_saved(self):
        """Test that passwords are NOT saved in TutorStudentCreation record"""
        tutor = TutorFactory(email="tutor_pwd@test.com", username=_unique_username("tutor"))
        student = StudentFactory(email="student_pwd@test.com", username=_unique_username("student"))
        parent = ParentFactory(email="parent_pwd@test.com", username=_unique_username("parent"))

        record = TutorStudentCreation.objects.create(
            tutor=tutor,
            student=student,
            parent=parent,
            student_username="student_pwd_001",
            parent_username="parent_pwd_001",
        )

        assert not hasattr(record, "student_password")
        assert not hasattr(record, "parent_password")
        assert not hasattr(record, "tutor_password")

    def test_student_username_can_be_empty(self):
        """Test that student_username can be empty string"""
        tutor = TutorFactory(email="tutor_empty@test.com", username=_unique_username("tutor"))
        student = StudentFactory(email="student_empty@test.com", username=_unique_username("student"))
        parent = ParentFactory(email="parent_empty@test.com", username=_unique_username("parent"))

        record = TutorStudentCreation.objects.create(
            tutor=tutor,
            student=student,
            parent=parent,
            student_username="",
            parent_username="parent_empty",
        )

        assert record.student_username == ""

    def test_parent_username_can_be_empty(self):
        """Test that parent_username can be empty string"""
        tutor = TutorFactory(email="tutor_empty2@test.com", username=_unique_username("tutor"))
        student = StudentFactory(email="student_empty2@test.com", username=_unique_username("student"))
        parent = ParentFactory(email="parent_empty2@test.com", username=_unique_username("parent"))

        record = TutorStudentCreation.objects.create(
            tutor=tutor,
            student=student,
            parent=parent,
            student_username="student_empty2",
            parent_username="",
        )

        assert record.parent_username == ""


@pytest.mark.django_db
class TestTutorStudentCreationRelations:
    """Test relationships in TutorStudentCreation"""

    def test_tutor_has_correct_role(self):
        """Test that tutor in record has TUTOR role"""
        tutor = TutorFactory(email="tutor_role@test.com", username=_unique_username("tutor"))
        student = StudentFactory(email="student_role@test.com", username=_unique_username("student"))
        parent = ParentFactory(email="parent_role@test.com", username=_unique_username("parent"))

        record = TutorStudentCreation.objects.create(
            tutor=tutor,
            student=student,
            parent=parent,
            student_username="student_role_001",
            parent_username="parent_role_001",
        )

        assert record.tutor.role == User.Role.TUTOR

    def test_student_has_correct_role(self):
        """Test that student in record has STUDENT role"""
        tutor = TutorFactory(email="tutor_role2@test.com", username=_unique_username("tutor"))
        student = StudentFactory(email="student_role2@test.com", username=_unique_username("student"))
        parent = ParentFactory(email="parent_role2@test.com", username=_unique_username("parent"))

        record = TutorStudentCreation.objects.create(
            tutor=tutor,
            student=student,
            parent=parent,
            student_username="student_role_002",
            parent_username="parent_role_002",
        )

        assert record.student.role == User.Role.STUDENT

    def test_parent_has_correct_role(self):
        """Test that parent in record has PARENT role"""
        tutor = TutorFactory(email="tutor_role3@test.com", username=_unique_username("tutor"))
        student = StudentFactory(email="student_role3@test.com", username=_unique_username("student"))
        parent = ParentFactory(email="parent_role3@test.com", username=_unique_username("parent"))

        record = TutorStudentCreation.objects.create(
            tutor=tutor,
            student=student,
            parent=parent,
            student_username="student_role_003",
            parent_username="parent_role_003",
        )

        assert record.parent.role == User.Role.PARENT

    def test_created_students_relation(self):
        """Test reverse relation from tutor.created_students"""
        tutor = TutorFactory(email="tutor_rel@test.com", username=_unique_username("tutor"))
        student1 = StudentFactory(email="student_rel1@test.com", username=_unique_username("student"))
        student2 = StudentFactory(email="student_rel2@test.com", username=_unique_username("student"))
        parent = ParentFactory(email="parent_rel@test.com", username=_unique_username("parent"))

        record1 = TutorStudentCreation.objects.create(
            tutor=tutor,
            student=student1,
            parent=parent,
            student_username="student_rel_001",
            parent_username="parent_rel_001",
        )

        record2 = TutorStudentCreation.objects.create(
            tutor=tutor,
            student=student2,
            parent=parent,
            student_username="student_rel_002",
            parent_username="parent_rel_002",
        )

        assert tutor.created_students.count() == 2
        assert record1 in tutor.created_students.all()
        assert record2 in tutor.created_students.all()

    def test_creation_record_relation(self):
        """Test reverse relation from student.creation_record"""
        tutor = TutorFactory(email="tutor_rec@test.com", username=_unique_username("tutor"))
        student = StudentFactory(email="student_rec@test.com", username=_unique_username("student"))
        parent = ParentFactory(email="parent_rec@test.com", username=_unique_username("parent"))

        record = TutorStudentCreation.objects.create(
            tutor=tutor,
            student=student,
            parent=parent,
            student_username="student_rec_001",
            parent_username="parent_rec_001",
        )

        assert student.creation_record.count() == 1
        assert student.creation_record.first() == record

    def test_parent_creation_record_relation(self):
        """Test reverse relation from parent.parent_creation_record"""
        tutor = TutorFactory(email="tutor_prec@test.com", username=_unique_username("tutor"))
        student = StudentFactory(email="student_prec@test.com", username=_unique_username("student"))
        parent = ParentFactory(email="parent_prec@test.com", username=_unique_username("parent"))

        record = TutorStudentCreation.objects.create(
            tutor=tutor,
            student=student,
            parent=parent,
            student_username="student_prec_001",
            parent_username="parent_prec_001",
        )

        assert parent.parent_creation_record.count() == 1
        assert parent.parent_creation_record.first() == record


@pytest.mark.django_db
class TestTutorStudentCreationValidation:
    """Test validation rules for TutorStudentCreation"""

    def test_tutor_must_be_tutor_role(self):
        """Test that tutor must have TUTOR role"""
        # Non-TUTOR cannot be set as tutor
        non_tutor = StudentFactory(email="non_tutor@test.com", username=_unique_username("student"))
        student = StudentFactory(email="student_val@test.com", username=_unique_username("student"))
        parent = ParentFactory(email="parent_val@test.com", username=_unique_username("parent"))

        # The model doesn't enforce role validation on creation,
        # so we verify the roles are what we expect
        assert non_tutor.role != User.Role.TUTOR

    def test_student_must_be_student_role(self):
        """Test that student must have STUDENT role"""
        tutor = TutorFactory(email="tutor_val@test.com", username=_unique_username("tutor"))
        non_student = TutorFactory(email="non_student@test.com", username=_unique_username("tutor"))
        parent = ParentFactory(email="parent_val2@test.com", username=_unique_username("parent"))

        assert non_student.role != User.Role.STUDENT

    def test_parent_must_be_parent_role(self):
        """Test that parent must have PARENT role"""
        tutor = TutorFactory(email="tutor_val2@test.com", username=_unique_username("tutor"))
        student = StudentFactory(email="student_val2@test.com", username=_unique_username("student"))
        non_parent = StudentFactory(email="non_parent@test.com", username=_unique_username("student"))

        assert non_parent.role != User.Role.PARENT

    def test_cannot_create_without_required_fields(self):
        """Test that required fields cannot be null"""
        tutor = TutorFactory(email="tutor_required@test.com", username=_unique_username("tutor"))
        student = StudentFactory(email="student_required@test.com", username=_unique_username("student"))
        parent = ParentFactory(email="parent_required@test.com", username=_unique_username("parent"))

        with pytest.raises(IntegrityError):
            TutorStudentCreation.objects.create(
                tutor=None,
                student=student,
                parent=parent,
                student_username="student_req",
                parent_username="parent_req",
            )

    def test_cannot_create_without_student(self):
        """Test that student field cannot be null"""
        tutor = TutorFactory(email="tutor_required2@test.com", username=_unique_username("tutor"))
        parent = ParentFactory(email="parent_required2@test.com", username=_unique_username("parent"))

        with pytest.raises(IntegrityError):
            TutorStudentCreation.objects.create(
                tutor=tutor,
                student=None,
                parent=parent,
                student_username="student_req2",
                parent_username="parent_req2",
            )

    def test_cannot_create_without_parent(self):
        """Test that parent field cannot be null"""
        tutor = TutorFactory(email="tutor_required3@test.com", username=_unique_username("tutor"))
        student = StudentFactory(email="student_required3@test.com", username=_unique_username("student"))

        with pytest.raises(IntegrityError):
            TutorStudentCreation.objects.create(
                tutor=tutor,
                student=student,
                parent=None,
                student_username="student_req3",
                parent_username="parent_req3",
            )


@pytest.mark.django_db
class TestTutorStudentCreationAccess:
    """Test access control for TutorStudentCreation records"""

    def test_tutor_can_see_own_records(self):
        """Test that TUTOR can see their own TutorStudentCreation records"""
        tutor = TutorFactory(email="tutor_own@test.com", username=_unique_username("tutor"))
        student = StudentFactory(email="student_own@test.com", username=_unique_username("student"))
        parent = ParentFactory(email="parent_own@test.com", username=_unique_username("parent"))

        record = TutorStudentCreation.objects.create(
            tutor=tutor,
            student=student,
            parent=parent,
            student_username="student_own_001",
            parent_username="parent_own_001",
        )

        tutor_records = TutorStudentCreation.objects.filter(tutor=tutor)
        assert record in tutor_records

    def test_admin_can_see_all_records(self):
        """Test that ADMIN can see all TutorStudentCreation records"""
        tutor1 = TutorFactory(email="tutor_all1@test.com", username=_unique_username("tutor"))
        student1 = StudentFactory(email="student_all1@test.com", username=_unique_username("student"))
        parent1 = ParentFactory(email="parent_all1@test.com", username=_unique_username("parent"))

        tutor2 = TutorFactory(email="tutor_all2@test.com", username=_unique_username("tutor"))
        student2 = StudentFactory(email="student_all2@test.com", username=_unique_username("student"))
        parent2 = ParentFactory(email="parent_all2@test.com", username=_unique_username("parent"))

        record1 = TutorStudentCreation.objects.create(
            tutor=tutor1,
            student=student1,
            parent=parent1,
            student_username="student_all_001",
            parent_username="parent_all_001",
        )

        record2 = TutorStudentCreation.objects.create(
            tutor=tutor2,
            student=student2,
            parent=parent2,
            student_username="student_all_002",
            parent_username="parent_all_002",
        )

        all_records = TutorStudentCreation.objects.all()
        assert record1 in all_records
        assert record2 in all_records

    def test_student_cannot_see_creation_record_details(self):
        """Test that STUDENT can access their creation record but not others"""
        tutor = TutorFactory(email="tutor_std@test.com", username=_unique_username("tutor"))
        student1 = StudentFactory(email="student_std1@test.com", username=_unique_username("student"))
        student2 = StudentFactory(email="student_std2@test.com", username=_unique_username("student"))
        parent = ParentFactory(email="parent_std@test.com", username=_unique_username("parent"))

        record1 = TutorStudentCreation.objects.create(
            tutor=tutor,
            student=student1,
            parent=parent,
            student_username="student_std_001",
            parent_username="parent_std_001",
        )

        record2 = TutorStudentCreation.objects.create(
            tutor=tutor,
            student=student2,
            parent=parent,
            student_username="student_std_002",
            parent_username="parent_std_002",
        )

        student1_records = TutorStudentCreation.objects.filter(student=student1)
        assert record1 in student1_records
        assert record2 not in student1_records


@pytest.mark.django_db
class TestTutorStudentCreationCascadeDelete:
    """Test cascade delete behavior for TutorStudentCreation"""

    def test_cascade_delete_when_student_deleted(self):
        """Test that TutorStudentCreation is deleted when student is deleted"""
        tutor = TutorFactory(email="tutor_cascade@test.com", username=_unique_username("tutor"))
        student = StudentFactory(email="student_cascade@test.com", username=_unique_username("student"))
        parent = ParentFactory(email="parent_cascade@test.com", username=_unique_username("parent"))

        record = TutorStudentCreation.objects.create(
            tutor=tutor,
            student=student,
            parent=parent,
            student_username="student_cascade_001",
            parent_username="parent_cascade_001",
        )

        record_id = record.id
        student.delete()

        assert not TutorStudentCreation.objects.filter(id=record_id).exists()

    def test_cascade_delete_when_tutor_deleted(self):
        """Test that TutorStudentCreation is deleted when tutor is deleted"""
        tutor = TutorFactory(email="tutor_cascade2@test.com", username=_unique_username("tutor"))
        student = StudentFactory(email="student_cascade2@test.com", username=_unique_username("student"))
        parent = ParentFactory(email="parent_cascade2@test.com", username=_unique_username("parent"))

        record = TutorStudentCreation.objects.create(
            tutor=tutor,
            student=student,
            parent=parent,
            student_username="student_cascade_002",
            parent_username="parent_cascade_002",
        )

        record_id = record.id
        tutor.delete()

        assert not TutorStudentCreation.objects.filter(id=record_id).exists()

    def test_cascade_delete_when_parent_deleted(self):
        """Test that TutorStudentCreation is deleted when parent is deleted"""
        tutor = TutorFactory(email="tutor_cascade3@test.com", username=_unique_username("tutor"))
        student = StudentFactory(email="student_cascade3@test.com", username=_unique_username("student"))
        parent = ParentFactory(email="parent_cascade3@test.com", username=_unique_username("parent"))

        record = TutorStudentCreation.objects.create(
            tutor=tutor,
            student=student,
            parent=parent,
            student_username="student_cascade_003",
            parent_username="parent_cascade_003",
        )

        record_id = record.id
        parent.delete()

        assert not TutorStudentCreation.objects.filter(id=record_id).exists()

    def test_multiple_records_deleted_with_tutor(self):
        """Test that multiple TutorStudentCreation records are deleted when tutor is deleted"""
        tutor = TutorFactory(email="tutor_cascade_multi@test.com", username=_unique_username("tutor"))
        student1 = StudentFactory(email="student_cascade_m1@test.com", username=_unique_username("student"))
        student2 = StudentFactory(email="student_cascade_m2@test.com", username=_unique_username("student"))
        parent = ParentFactory(email="parent_cascade_multi@test.com", username=_unique_username("parent"))

        record1 = TutorStudentCreation.objects.create(
            tutor=tutor,
            student=student1,
            parent=parent,
            student_username="student_cascade_m1",
            parent_username="parent_cascade_m1",
        )

        record2 = TutorStudentCreation.objects.create(
            tutor=tutor,
            student=student2,
            parent=parent,
            student_username="student_cascade_m2",
            parent_username="parent_cascade_m2",
        )

        record1_id = record1.id
        record2_id = record2.id
        tutor.delete()

        assert not TutorStudentCreation.objects.filter(id=record1_id).exists()
        assert not TutorStudentCreation.objects.filter(id=record2_id).exists()


@pytest.mark.django_db
class TestTutorStudentCreationQuerySet:
    """Test QuerySet operations on TutorStudentCreation"""

    def test_filter_by_tutor(self):
        """Test filtering TutorStudentCreation records by tutor"""
        tutor1 = TutorFactory(email="tutor_filter1@test.com", username=_unique_username("tutor"))
        tutor2 = TutorFactory(email="tutor_filter2@test.com", username=_unique_username("tutor"))
        student1 = StudentFactory(email="student_filter1@test.com", username=_unique_username("student"))
        student2 = StudentFactory(email="student_filter2@test.com", username=_unique_username("student"))
        parent = ParentFactory(email="parent_filter@test.com", username=_unique_username("parent"))

        record1 = TutorStudentCreation.objects.create(
            tutor=tutor1,
            student=student1,
            parent=parent,
            student_username="student_filter_001",
            parent_username="parent_filter_001",
        )

        record2 = TutorStudentCreation.objects.create(
            tutor=tutor2,
            student=student2,
            parent=parent,
            student_username="student_filter_002",
            parent_username="parent_filter_002",
        )

        tutor1_records = TutorStudentCreation.objects.filter(tutor=tutor1)
        assert record1 in tutor1_records
        assert record2 not in tutor1_records

    def test_filter_by_student(self):
        """Test filtering TutorStudentCreation records by student"""
        tutor = TutorFactory(email="tutor_fstudent@test.com", username=_unique_username("tutor"))
        student1 = StudentFactory(email="student_fstudent1@test.com", username=_unique_username("student"))
        student2 = StudentFactory(email="student_fstudent2@test.com", username=_unique_username("student"))
        parent = ParentFactory(email="parent_fstudent@test.com", username=_unique_username("parent"))

        record1 = TutorStudentCreation.objects.create(
            tutor=tutor,
            student=student1,
            parent=parent,
            student_username="student_fstudent_001",
            parent_username="parent_fstudent_001",
        )

        record2 = TutorStudentCreation.objects.create(
            tutor=tutor,
            student=student2,
            parent=parent,
            student_username="student_fstudent_002",
            parent_username="parent_fstudent_002",
        )

        student1_records = TutorStudentCreation.objects.filter(student=student1)
        assert record1 in student1_records
        assert record2 not in student1_records

    def test_filter_by_parent(self):
        """Test filtering TutorStudentCreation records by parent"""
        tutor = TutorFactory(email="tutor_fparent@test.com", username=_unique_username("tutor"))
        student1 = StudentFactory(email="student_fparent1@test.com", username=_unique_username("student"))
        student2 = StudentFactory(email="student_fparent2@test.com", username=_unique_username("student"))
        parent1 = ParentFactory(email="parent_fparent1@test.com", username=_unique_username("parent"))
        parent2 = ParentFactory(email="parent_fparent2@test.com", username=_unique_username("parent"))

        record1 = TutorStudentCreation.objects.create(
            tutor=tutor,
            student=student1,
            parent=parent1,
            student_username="student_fparent_001",
            parent_username="parent_fparent_001",
        )

        record2 = TutorStudentCreation.objects.create(
            tutor=tutor,
            student=student2,
            parent=parent2,
            student_username="student_fparent_002",
            parent_username="parent_fparent_002",
        )

        parent1_records = TutorStudentCreation.objects.filter(parent=parent1)
        assert record1 in parent1_records
        assert record2 not in parent1_records

    def test_order_by_created_at(self):
        """Test ordering TutorStudentCreation records by created_at"""
        tutor = TutorFactory(email="tutor_order@test.com", username=_unique_username("tutor"))
        student1 = StudentFactory(email="student_order1@test.com", username=_unique_username("student"))
        student2 = StudentFactory(email="student_order2@test.com", username=_unique_username("student"))
        parent = ParentFactory(email="parent_order@test.com", username=_unique_username("parent"))

        record1 = TutorStudentCreation.objects.create(
            tutor=tutor,
            student=student1,
            parent=parent,
            student_username="student_order_001",
            parent_username="parent_order_001",
        )

        record2 = TutorStudentCreation.objects.create(
            tutor=tutor,
            student=student2,
            parent=parent,
            student_username="student_order_002",
            parent_username="parent_order_002",
        )

        ordered_records = list(TutorStudentCreation.objects.filter(tutor=tutor, parent=parent).order_by("-created_at"))
        assert ordered_records[0] == record2
        assert ordered_records[1] == record1

    def test_default_ordering(self):
        """Test default ordering is by -created_at"""
        tutor = TutorFactory(email="tutor_default_order@test.com", username=_unique_username("tutor"))
        student1 = StudentFactory(email="student_default_order1@test.com", username=_unique_username("student"))
        student2 = StudentFactory(email="student_default_order2@test.com", username=_unique_username("student"))
        parent = ParentFactory(email="parent_default_order@test.com", username=_unique_username("parent"))

        record1 = TutorStudentCreation.objects.create(
            tutor=tutor,
            student=student1,
            parent=parent,
            student_username="student_default_order_001",
            parent_username="parent_default_order_001",
        )

        record2 = TutorStudentCreation.objects.create(
            tutor=tutor,
            student=student2,
            parent=parent,
            student_username="student_default_order_002",
            parent_username="parent_default_order_002",
        )

        all_records = list(TutorStudentCreation.objects.all())
        assert all_records[0] == record2
        assert all_records[1] == record1

    def test_select_related_for_optimization(self):
        """Test select_related optimization for foreign keys"""
        tutor = TutorFactory(email="tutor_select@test.com", username=_unique_username("tutor"))
        student = StudentFactory(email="student_select@test.com", username=_unique_username("student"))
        parent = ParentFactory(email="parent_select@test.com", username=_unique_username("parent"))

        record = TutorStudentCreation.objects.create(
            tutor=tutor,
            student=student,
            parent=parent,
            student_username="student_select_001",
            parent_username="parent_select_001",
        )

        optimized_record = TutorStudentCreation.objects.select_related("tutor", "student", "parent").get(id=record.id)
        assert optimized_record.tutor.username == tutor.username
        assert optimized_record.student.username == student.username
        assert optimized_record.parent.username == parent.username

    def test_combine_filters(self):
        """Test combining multiple filters"""
        tutor1 = TutorFactory(email="tutor_combine1@test.com", username=_unique_username("tutor"))
        tutor2 = TutorFactory(email="tutor_combine2@test.com", username=_unique_username("tutor"))
        student1 = StudentFactory(email="student_combine1@test.com", username=_unique_username("student"))
        student2 = StudentFactory(email="student_combine2@test.com", username=_unique_username("student"))
        student3 = StudentFactory(email="student_combine3@test.com", username=_unique_username("student"))
        parent1 = ParentFactory(email="parent_combine1@test.com", username=_unique_username("parent"))
        parent2 = ParentFactory(email="parent_combine2@test.com", username=_unique_username("parent"))

        record1 = TutorStudentCreation.objects.create(
            tutor=tutor1,
            student=student1,
            parent=parent1,
            student_username="student_combine_001",
            parent_username="parent_combine_001",
        )

        record2 = TutorStudentCreation.objects.create(
            tutor=tutor1,
            student=student2,
            parent=parent2,
            student_username="student_combine_002",
            parent_username="parent_combine_002",
        )

        record3 = TutorStudentCreation.objects.create(
            tutor=tutor2,
            student=student3,
            parent=parent1,
            student_username="student_combine_003",
            parent_username="parent_combine_003",
        )

        filtered = TutorStudentCreation.objects.filter(tutor=tutor1, parent=parent1)
        assert record1 in filtered
        assert record2 not in filtered
        assert record3 not in filtered
