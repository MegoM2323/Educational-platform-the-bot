"""
Query Optimization Tests for Report Generation Service

Tests verify that prefetch_related optimizations work correctly
and that database queries are minimized for bulk operations.
"""

from django.test import TestCase
from django.contrib.auth import get_user_model
from django.utils import timezone
from datetime import timedelta

from chat.models import ChatRoom, ChatParticipant
from reports.services.generation_service import ReportGenerationService

User = get_user_model()


class PrefetchQueryCountTest(TestCase):
    """Test query counts for optimized methods."""

    def setUp(self):
        """Set up test data."""
        # Create 100 students
        self.students = []
        for i in range(100):
            student = User.objects.create_user(
                username=f"student_{i:03d}",
                email=f"student_{i:03d}@test.com",
                password="testpass123",
                role=User.Role.STUDENT,
                first_name=f"Student",
                last_name=f"Test{i:03d}",
            )
            self.students.append(student)

        # Create teacher
        self.teacher = User.objects.create_user(
            username="teacher_001",
            email="teacher@test.com",
            password="testpass123",
            role=User.Role.TEACHER,
            first_name="Teacher",
            last_name="Test",
        )

    def test_collect_students_progress_optimized_query_count(self):
        """
        Verify that _collect_students_progress_data_optimized uses 4 queries
        regardless of student count (bulk operation optimization).

        Queries:
        1. User objects with prefetch_related
        2. AssignmentSubmission + assignment via Prefetch
        3. MaterialProgress + material via Prefetch
        4. Chat counts + LessonProgress
        """
        service = ReportGenerationService(self.teacher, "student_progress")

        filters = {
            "date_range": {
                "start_date": timezone.now().date() - timedelta(days=30),
                "end_date": timezone.now().date(),
            }
        }

        # Should use exactly 4 queries for 100 students
        with self.assertNumQueries(4):
            result = service._collect_students_progress_data_optimized(
                self.students, filters
            )

        # Verify we got results for all students
        self.assertEqual(len(result), len(self.students))

    def test_collect_students_progress_empty_list(self):
        """Verify handling of empty student list (0 queries)."""
        service = ReportGenerationService(self.teacher, "student_progress")

        with self.assertNumQueries(0):
            result = service._collect_students_progress_data_optimized([])

        self.assertEqual(result, {})

    def test_collect_students_progress_single_student(self):
        """Verify that even single student uses 4 queries (optimized path)."""
        service = ReportGenerationService(self.teacher, "student_progress")

        filters = {
            "date_range": {
                "start_date": timezone.now().date() - timedelta(days=30),
                "end_date": timezone.now().date(),
            }
        }

        # Single student should still use 4 queries (same optimized path)
        with self.assertNumQueries(4):
            result = service._collect_students_progress_data_optimized(
                [self.students[0]], filters
            )

        self.assertEqual(len(result), 1)

    def test_collect_students_progress_large_batch(self):
        """Verify that 100 students uses same 4 queries (no N+1)."""
        service = ReportGenerationService(self.teacher, "student_progress")

        filters = {
            "date_range": {
                "start_date": timezone.now().date() - timedelta(days=30),
                "end_date": timezone.now().date(),
            }
        }

        # 100 students should still be 4 queries (no N+1 pattern)
        with self.assertNumQueries(4):
            result = service._collect_students_progress_data_optimized(
                self.students, filters
            )

        self.assertEqual(len(result), 100)

    def test_result_structure_complete(self):
        """Verify result structure has all required fields."""
        service = ReportGenerationService(self.teacher, "student_progress")

        filters = {
            "date_range": {
                "start_date": timezone.now().date() - timedelta(days=30),
                "end_date": timezone.now().date(),
            }
        }

        with self.assertNumQueries(4):
            result = service._collect_students_progress_data_optimized(
                self.students[:10], filters
            )

        # Check structure for first student
        for student_id, student_data in result.items():
            self.assertIn("student", student_data)
            self.assertIn("period", student_data)
            self.assertIn("material_progress", student_data)
            self.assertIn("assignment_submissions", student_data)
            self.assertIn("kg_progress", student_data)
            self.assertIn("chat_count", student_data)

            # Verify student info
            self.assertIn("id", student_data["student"])
            self.assertIn("name", student_data["student"])
            self.assertIn("email", student_data["student"])

            # All progress lists should be lists
            self.assertIsInstance(student_data["material_progress"], list)
            self.assertIsInstance(student_data["assignment_submissions"], list)
            self.assertIsInstance(student_data["kg_progress"], list)
            self.assertIsInstance(student_data["chat_count"], int)
            break  # Just check first one
