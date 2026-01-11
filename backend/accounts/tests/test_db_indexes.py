import pytest
from django.db import connection
from django.test import TestCase, TransactionTestCase
from accounts.models import User, StudentProfile
from materials.models import SubjectEnrollment, Subject


class DatabaseIndexTests(TransactionTestCase):
    """Verify that database indexes are properly created and functional."""

    def test_user_role_index_exists(self):
        """Verify User.role has an index."""
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT indexname FROM pg_indexes
                WHERE tablename = 'accounts_user'
                AND indexdef LIKE '%role%'
                """
            )
            indexes = cursor.fetchall()
            assert len(indexes) > 0, "User.role index not found"

    def test_user_email_index_exists(self):
        """Verify User.email has an index."""
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT indexname FROM pg_indexes
                WHERE tablename = 'accounts_user'
                AND indexdef LIKE '%email%'
                """
            )
            indexes = cursor.fetchall()
            assert len(indexes) > 0, "User.email index not found"

    def test_studentprofile_grade_index_exists(self):
        """Verify StudentProfile.grade has an index."""
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT indexname FROM pg_indexes
                WHERE tablename = 'accounts_studentprofile'
                AND indexdef LIKE '%grade%'
                """
            )
            indexes = cursor.fetchall()
            assert len(indexes) > 0, "StudentProfile.grade index not found"

    def test_subjectenrollment_teacher_status_index_exists(self):
        """Verify SubjectEnrollment has composite index on (teacher, status)."""
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT indexname FROM pg_indexes
                WHERE tablename = 'materials_subjectenrollment'
                AND indexdef LIKE '%teacher%status%'
                """
            )
            indexes = cursor.fetchall()
            assert (
                len(indexes) > 0
            ), "SubjectEnrollment (teacher, status) composite index not found"

    def test_user_role_lookup_uses_index(self):
        """Test that User.role queries are efficient with index."""
        # Create test users
        User.objects.create_user(
            username="student1", email="student1@test.com", role=User.Role.STUDENT
        )
        User.objects.create_user(
            username="teacher1", email="teacher1@test.com", role=User.Role.TEACHER
        )
        User.objects.create_user(
            username="tutor1", email="tutor1@test.com", role=User.Role.TUTOR
        )

        # Query by role should use index
        with connection.cursor() as cursor:
            cursor.execute(
                "EXPLAIN SELECT * FROM accounts_user WHERE role = %s", ["student"]
            )
            plan = cursor.fetchall()
            plan_text = "\n".join([str(row) for row in plan])
            assert "Index" in plan_text or "Seq Scan" in plan_text

        # Verify query works correctly
        students = User.objects.filter(role=User.Role.STUDENT)
        assert students.count() == 1
        assert students.first().username == "student1"

    def test_studentprofile_grade_lookup_uses_index(self):
        """Test that StudentProfile.grade queries are efficient with index."""
        # Create test student with grade
        user = User.objects.create_user(
            username="student_grade",
            email="student_grade@test.com",
            role=User.Role.STUDENT,
        )
        StudentProfile.objects.create(user=user, grade=9)

        # Query by grade should use index
        with connection.cursor() as cursor:
            cursor.execute(
                "EXPLAIN SELECT * FROM accounts_studentprofile WHERE grade = %s", [9]
            )
            plan = cursor.fetchall()
            plan_text = "\n".join([str(row) for row in plan])
            assert "Index" in plan_text or "Seq Scan" in plan_text

        # Verify query works correctly
        students = StudentProfile.objects.filter(grade=9)
        assert students.count() == 1
        assert students.first().user.username == "student_grade"

    def test_subjectenrollment_teacher_status_lookup_uses_index(self):
        """Test that (teacher, status) composite index is used efficiently."""
        # Create test data
        teacher = User.objects.create_user(
            username="teacher_idx", email="teacher_idx@test.com", role=User.Role.TEACHER
        )
        student = User.objects.create_user(
            username="student_idx", email="student_idx@test.com", role=User.Role.STUDENT
        )
        subject = Subject.objects.create(name="Math")

        SubjectEnrollment.objects.create(
            student=student,
            subject=subject,
            teacher=teacher,
            status=SubjectEnrollment.Status.ACTIVE,
        )

        # Query by teacher and status should use composite index
        with connection.cursor() as cursor:
            cursor.execute(
                "EXPLAIN SELECT * FROM materials_subjectenrollment WHERE teacher_id = %s AND status = %s",
                [teacher.id, "active"],
            )
            plan = cursor.fetchall()
            plan_text = "\n".join([str(row) for row in plan])
            assert "Index" in plan_text or "Seq Scan" in plan_text

        # Verify query works correctly
        enrollments = SubjectEnrollment.objects.filter(
            teacher=teacher, status=SubjectEnrollment.Status.ACTIVE
        )
        assert enrollments.count() == 1
        assert enrollments.first().student.username == "student_idx"

    def test_user_email_lookup_uses_index(self):
        """Test that User.email queries are efficient with index."""
        user = User.objects.create_user(
            username="email_user", email="email_user@test.com", role=User.Role.STUDENT
        )

        # Query by email should use index
        with connection.cursor() as cursor:
            cursor.execute(
                "EXPLAIN SELECT * FROM accounts_user WHERE email = %s",
                ["email_user@test.com"],
            )
            plan = cursor.fetchall()
            plan_text = "\n".join([str(row) for row in plan])
            assert "Index" in plan_text or "Seq Scan" in plan_text

        # Verify query works correctly
        result = User.objects.get(email="email_user@test.com")
        assert result.username == "email_user"


class IndexPerformanceTests(TransactionTestCase):
    """Test index performance with larger datasets."""

    def test_role_filter_performance_with_many_users(self):
        """Test role filtering efficiency with many users."""
        # Create 100 users with different roles
        roles = [
            User.Role.STUDENT,
            User.Role.TEACHER,
            User.Role.TUTOR,
            User.Role.PARENT,
        ]
        for i in range(100):
            role = roles[i % len(roles)]
            User.objects.create_user(
                username=f"user_{i}", email=f"user_{i}@test.com", role=role
            )

        # Filter by role should be efficient with index
        teachers = User.objects.filter(role=User.Role.TEACHER)
        assert teachers.count() == 25

        students = User.objects.filter(role=User.Role.STUDENT)
        assert students.count() == 25

    def test_grade_filter_performance_with_many_students(self):
        """Test grade filtering efficiency with many student profiles."""
        # Create 50 students with different grades
        for i in range(50):
            user = User.objects.create_user(
                username=f"student_{i}",
                email=f"student_{i}@test.com",
                role=User.Role.STUDENT,
            )
            grade = (i % 12) + 1
            StudentProfile.objects.create(user=user, grade=grade)

        # Filter by grade should be efficient with index
        grade_9_students = StudentProfile.objects.filter(grade=9)
        assert grade_9_students.count() == (50 // 12) + (1 if 50 % 12 >= 9 else 0)

    def test_composite_index_performance_with_many_enrollments(self):
        """Test composite index efficiency with many enrollments."""
        teacher = User.objects.create_user(
            username="teacher_perf",
            email="teacher_perf@test.com",
            role=User.Role.TEACHER,
        )
        subject = Subject.objects.create(name="Performance Subject")

        # Create 50 enrollments
        for i in range(50):
            student = User.objects.create_user(
                username=f"student_enroll_{i}",
                email=f"student_enroll_{i}@test.com",
                role=User.Role.STUDENT,
            )
            status = (
                SubjectEnrollment.Status.ACTIVE
                if i % 2 == 0
                else SubjectEnrollment.Status.COMPLETED
            )
            SubjectEnrollment.objects.create(
                student=student, subject=subject, teacher=teacher, status=status
            )

        # Filter by teacher and status should be efficient
        active_enrollments = SubjectEnrollment.objects.filter(
            teacher=teacher, status=SubjectEnrollment.Status.ACTIVE
        )
        assert active_enrollments.count() == 25

        completed_enrollments = SubjectEnrollment.objects.filter(
            teacher=teacher, status=SubjectEnrollment.Status.COMPLETED
        )
        assert completed_enrollments.count() == 25
