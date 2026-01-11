"""
Tests for N+1 query optimization in report generation.

Verifies that the optimized method uses prefetch_related and Prefetch objects
to minimize database queries when collecting progress data for multiple students.

Expected: ~4 queries instead of N*4 for N students.
"""

from datetime import datetime, timedelta
from django.test import TestCase, TransactionTestCase
from django.test.utils import override_settings
from django.db import connection
from django.db.models import Count
from django.contrib.auth import get_user_model
from django.utils import timezone

from assignments.models import Assignment, AssignmentSubmission
from materials.models import Material, MaterialProgress, Subject
from chat.models import ChatRoom, ChatParticipant
from knowledge_graph.models import LessonProgress, Element
from accounts.factories import UserFactory
from reports.services.generation_service import ReportGenerationService

User = get_user_model()


class N1OptimizationTestCase(TransactionTestCase):
    """Test cases for N+1 query optimization."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()

    def setUp(self):
        """Set up test data with multiple students."""
        self.teacher = UserFactory(
            role=User.Role.TEACHER,
            first_name='Teacher',
            last_name='Test'
        )

        self.students = []
        for i in range(100):
            student = UserFactory(
                role=User.Role.STUDENT,
                first_name=f'Student{i}',
                last_name='Test'
            )
            self.students.append(student)

        # Create subject
        self.subject = Subject.objects.create(name='Mathematics')

        # Create materials
        self.materials = [
            Material.objects.create(
                title=f'Material {i}',
                description=f'Description {i}',
                content=f'Content {i}',
                subject=self.subject,
                author=self.teacher
            )
            for i in range(10)
        ]

        # Create assignments
        self.assignments = [
            Assignment.objects.create(
                title=f'Assignment {i}',
                description=f'Description {i}',
                max_score=100,
                due_date=timezone.now() + timedelta(days=7),
                author=self.teacher
            )
            for i in range(10)
        ]

        # Create submissions for each student
        for student in self.students:
            for assignment in self.assignments[:5]:  # 5 assignments per student
                AssignmentSubmission.objects.create(
                    student=student,
                    assignment=assignment,
                    score=85,
                    status='submitted',
                    submitted_at=timezone.now() - timedelta(days=5)
                )

        # Create material progress for each student
        for student in self.students:
            for material in self.materials[:8]:  # 8 materials per student
                MaterialProgress.objects.create(
                    student=student,
                    material=material,
                    progress_percentage=75,
                    time_spent=120,
                    is_completed=True,
                    last_accessed=timezone.now() - timedelta(days=2)
                )

        # Create knowledge graph progress
        self.element = Element.objects.create(
            title='Test Element',
            element_type='theory'
        )

        for student in self.students:
            LessonProgress.objects.create(
                student=student,
                element=self.element,
                progress_percentage=80,
                is_completed=True,
                updated_at=timezone.now() - timedelta(days=1)
            )

        # Create chat rooms
        self.chat_room = ChatRoom.objects.create(
            name='Test Chat',
            created_by=self.teacher
        )

        for student in self.students[:50]:  # Add 50 students to chat
            ChatParticipant.objects.create(
                chat_room=self.chat_room,
                user=student
            )

    def test_optimized_query_count_100_students(self):
        """
        Test that optimized method uses exactly 4 queries for 100 students.

        Expected query breakdown:
        1. User.objects.filter() with prefetch_related (2 nested queries for prefetch)
        2. AssignmentSubmission.objects.filter() for submissions
        3. MaterialProgress.objects.filter() for material progress
        4. ChatRoom.objects.filter().values().annotate() for chat counts
        5. LessonProgress.objects.filter() for knowledge graph progress
        """
        service = ReportGenerationService(self.teacher, 'student_progress')

        with self.assertNumQueries(5):
            result = service._collect_students_progress_data_optimized(
                students=self.students,
                filters={
                    'date_range': {
                        'start_date': timezone.now().date() - timedelta(days=30),
                        'end_date': timezone.now().date()
                    }
                }
            )

    def test_optimized_method_returns_correct_structure(self):
        """Test that optimized method returns data in correct structure."""
        service = ReportGenerationService(self.teacher, 'student_progress')

        result = service._collect_students_progress_data_optimized(
            students=self.students[:10],
            filters={
                'date_range': {
                    'start_date': timezone.now().date() - timedelta(days=30),
                    'end_date': timezone.now().date()
                }
            }
        )

        # Check we got results for 10 students
        self.assertEqual(len(result), 10)

        # Check each student result has correct structure
        for student_id, student_data in result.items():
            self.assertIn('student', student_data)
            self.assertIn('period', student_data)
            self.assertIn('material_progress', student_data)
            self.assertIn('assignment_submissions', student_data)
            self.assertIn('kg_progress', student_data)
            self.assertIn('chat_count', student_data)

            # Check student object structure
            student_obj = student_data['student']
            self.assertIn('id', student_obj)
            self.assertIn('name', student_obj)
            self.assertIn('email', student_obj)
            self.assertIn('role', student_obj)

            # Check period structure
            period = student_data['period']
            self.assertIn('start', period)
            self.assertIn('end', period)

    def test_optimized_method_includes_all_data(self):
        """Test that optimized method includes all student data correctly."""
        service = ReportGenerationService(self.teacher, 'student_progress')

        result = service._collect_students_progress_data_optimized(
            students=self.students[:5],
            filters={}
        )

        # For each student, verify all expected counts
        for student_id, data in result.items():
            # Should have 5 submissions
            self.assertEqual(len(data['assignment_submissions']), 5)

            # Should have 8 material progress entries
            self.assertEqual(len(data['material_progress']), 8)

            # Should have 1 knowledge graph progress entry
            self.assertEqual(len(data['kg_progress']), 1)

            # Chat count should be correct (50 students in chat)
            if student_id in [s.id for s in self.students[:50]]:
                self.assertEqual(data['chat_count'], 1)
            else:
                self.assertEqual(data['chat_count'], 0)

    def test_optimized_method_with_empty_students_list(self):
        """Test optimized method handles empty student list."""
        teacher = UserFactory(role=User.Role.TEACHER)
        service = ReportGenerationService(teacher, 'student_progress')

        result = service._collect_students_progress_data_optimized(
            students=[],
            filters={}
        )

        self.assertEqual(result, {})

    def test_optimized_method_respects_date_range(self):
        """Test that optimized method respects date range filters."""
        # Create a submission with future date
        future_date = timezone.now() + timedelta(days=40)
        future_submission = AssignmentSubmission.objects.create(
            student=self.students[0],
            assignment=self.assignments[0],
            score=90,
            status='submitted',
            submitted_at=future_date
        )

        service = ReportGenerationService(self.teacher, 'student_progress')

        # Query with past date range (should not include future submission)
        result = service._collect_students_progress_data_optimized(
            students=[self.students[0]],
            filters={
                'date_range': {
                    'start_date': timezone.now().date() - timedelta(days=30),
                    'end_date': timezone.now().date()
                }
            }
        )

        # Should have 5 original submissions, not 6
        student_data = result[self.students[0].id]
        self.assertEqual(len(student_data['assignment_submissions']), 5)

    def test_performance_improvement_vs_naive_approach(self):
        """
        Benchmark: Compare query count between optimized and naive approaches.

        This test demonstrates the N+1 problem and its fix.
        """
        service = ReportGenerationService(self.teacher, 'student_progress')

        # Optimized approach
        with self.assertNumQueries(5):
            optimized_result = service._collect_students_progress_data_optimized(
                students=self.students[:100],
                filters={
                    'date_range': {
                        'start_date': timezone.now().date() - timedelta(days=30),
                        'end_date': timezone.now().date()
                    }
                }
            )

        # Naive approach: query data for each student individually
        naive_results = {}
        with self.assertNumQueries(400):  # ~4 queries per student * 100 students
            for student in self.students:
                assignments = AssignmentSubmission.objects.filter(
                    student=student,
                    submitted_at__date__range=[
                        timezone.now().date() - timedelta(days=30),
                        timezone.now().date()
                    ]
                ).select_related('assignment')

                materials = MaterialProgress.objects.filter(
                    student=student,
                    last_accessed__date__range=[
                        timezone.now().date() - timedelta(days=30),
                        timezone.now().date()
                    ]
                ).select_related('material')

                chat_count = ChatRoom.objects.filter(
                    participants__user=student
                ).count()

                lessons = LessonProgress.objects.filter(
                    student=student,
                    updated_at__date__range=[
                        timezone.now().date() - timedelta(days=30),
                        timezone.now().date()
                    ]
                ).select_related('element')

                naive_results[student.id] = {
                    'assignments': list(assignments),
                    'materials': list(materials),
                    'chat_count': chat_count,
                    'lessons': list(lessons)
                }

        # Both approaches should return data for 100 students
        self.assertEqual(len(optimized_result), 100)
        self.assertEqual(len(naive_results), 100)

    def test_data_consistency_after_optimization(self):
        """Test that optimized method produces consistent results with original data."""
        service = ReportGenerationService(self.teacher, 'student_progress')

        student = self.students[0]
        result = service._collect_students_progress_data_optimized(
            students=[student],
            filters={}
        )

        student_data = result[student.id]

        # Verify exact counts match database
        actual_submissions = AssignmentSubmission.objects.filter(
            student=student
        ).count()
        self.assertEqual(len(student_data['assignment_submissions']), actual_submissions)

        actual_materials = MaterialProgress.objects.filter(
            student=student
        ).count()
        self.assertEqual(len(student_data['material_progress']), actual_materials)

        actual_chat_count = ChatRoom.objects.filter(
            participants__user=student
        ).distinct().count()
        self.assertEqual(student_data['chat_count'], actual_chat_count)

        actual_kg_progress = LessonProgress.objects.filter(
            student=student
        ).count()
        self.assertEqual(len(student_data['kg_progress']), actual_kg_progress)
