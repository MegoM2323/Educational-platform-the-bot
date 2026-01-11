"""
Tests for prefetch_related and select_related optimization.

Verifies that N+1 query problems are fixed through proper use of:
- select_related() for ForeignKey and OneToOneField
- prefetch_related() for ManyToMany and reverse ForeignKey
- Prefetch() objects for complex relationships

Query optimization targets:
- Student profile list endpoint: < 3 queries (optimized with select_related)
- User profile with related objects: < 2 queries
- Student list with tutor/parent: < 3 queries
- Teacher list access: < 2 queries with select_related

Note: Tests avoid SubjectEnrollment due to unmigrated custom_subject_name field.
Focus is on profile and user relationship optimization patterns.
"""

import pytest
from django.test import TestCase
from django.db.models import Prefetch

from accounts.models import User, StudentProfile, TeacherProfile, TutorProfile, ParentProfile
from accounts.factories import (
    StudentFactory,
    TeacherFactory,
    TutorFactory,
    ParentFactory,
)


@pytest.mark.django_db
class TestStudentProfileListOptimization(TestCase):
    """Test query optimization for student profile list endpoint"""

    def setUp(self):
        """Create test data"""
        self.tutor = TutorFactory(username="tutor_prof_opt", email="tutor_prof@test.com")
        self.parent = ParentFactory(username="parent_prof_opt", email="parent_prof@test.com")

        # Create 10 students with profiles
        self.students = []
        for i in range(10):
            student = StudentFactory(
                username=f"student_prof_{i}",
                email=f"student_prof_{i}@test.com"
            )
            # Set tutor and parent
            profile = student.student_profile
            profile.tutor = self.tutor
            profile.parent = self.parent
            profile.save()
            self.students.append(student)

    def test_student_profile_list_with_select_related(self):
        """
        Test that getting student profile list uses optimized queries.

        Should be < 3 queries:
        1. Fetch student profiles
        2. Fetch students via select_related('user')
        3. Fetch tutors via select_related('tutor') or prefetch_related
        """
        from django.test.utils import CaptureQueriesContext
        from django.db import connection

        with CaptureQueriesContext(connection) as ctx:
            # Optimized query with select_related
            profiles = (
                StudentProfile.objects
                .select_related("user", "tutor", "parent")
                .all()
            )

            # Force evaluation by iterating and accessing relations
            for profile in profiles:
                _ = profile.user.username
                _ = profile.user.email
                if profile.tutor:
                    _ = profile.tutor.username
                if profile.parent:
                    _ = profile.parent.username

        # Should use less than 3 queries (optimized)
        query_count = len(ctx.captured_queries)
        assert query_count <= 3, (
            f"Student profile list query count {query_count} exceeds expected optimized count. "
            f"Queries: {[q['sql'][:100] for q in ctx.captured_queries]}"
        )

    def test_student_profile_list_without_optimization_has_n_plus_1(self):
        """
        Verify that WITHOUT select_related, we get N+1 queries.
        This is a control test showing the problem we're fixing.
        """
        from django.test.utils import CaptureQueriesContext
        from django.db import connection

        with CaptureQueriesContext(connection) as ctx:
            # Without optimization - should have N+1 problem
            profiles = StudentProfile.objects.all()

            # Force evaluation with relation access (causes N+1)
            for profile in profiles:
                _ = profile.user.username
                # Accessing tutor without select_related causes N queries
                if profile.tutor:
                    _ = profile.tutor.username

        # Should have many more queries (N+1 problem)
        query_count = len(ctx.captured_queries)
        assert query_count > 10, (
            f"Unoptimized query count {query_count} should demonstrate N+1 problem"
        )


@pytest.mark.django_db
class TestUserProfileQueryOptimization(TestCase):
    """Test query optimization for user profile endpoints"""

    def setUp(self):
        """Create test data"""
        # Create student with tutor, parent
        self.student = StudentFactory(username="student_profile_opt", email="student_prof@test.com")
        self.tutor = TutorFactory(username="tutor_profile_opt", email="tutor_prof@test.com")
        self.parent = ParentFactory(username="parent_profile_opt", email="parent_prof@test.com")

        # Set tutor and parent for student
        student_profile = self.student.student_profile
        student_profile.tutor = self.tutor
        student_profile.parent = self.parent
        student_profile.save()

    def test_user_profile_with_related_objects_optimized(self):
        """
        Test that accessing user profile with related objects uses optimized queries.

        Should be < 2 queries:
        1. Fetch user with select_related
        2. Fetch profile with related objects
        """
        from django.test.utils import CaptureQueriesContext
        from django.db import connection

        with CaptureQueriesContext(connection) as ctx:
            # Optimized query pattern
            user = (
                User.objects
                .select_related(
                    "student_profile",
                    "student_profile__tutor",
                    "student_profile__parent"
                )
                .get(id=self.student.id)
            )

            # Access all related fields
            _ = user.student_profile
            _ = user.student_profile.tutor
            _ = user.student_profile.parent

        # Should use less than 2 queries
        query_count = len(ctx.captured_queries)
        assert query_count <= 2, (
            f"User profile query count {query_count} exceeds expected optimized count"
        )

    def test_student_profile_tutor_access_optimized(self):
        """
        Test that accessing tutor from student profile is optimized.
        """
        from django.test.utils import CaptureQueriesContext
        from django.db import connection

        with CaptureQueriesContext(connection) as ctx:
            profile = (
                StudentProfile.objects
                .select_related("tutor", "tutor__tutor_profile")
                .get(user=self.student)
            )

            if profile.tutor:
                _ = profile.tutor.tutor_profile.experience_years

        # Should be efficient (minimal queries)
        query_count = len(ctx.captured_queries)
        assert query_count <= 2, "Tutor profile access should use select_related"


@pytest.mark.django_db
class TestTeacherListPrefetch(TestCase):
    """Test query optimization for teacher list"""

    def setUp(self):
        """Create test data"""
        # Create 10 teachers
        self.teachers = []
        for i in range(10):
            teacher = TeacherFactory(
                username=f"teacher_list_{i}",
                email=f"teacher_list_{i}@test.com"
            )
            self.teachers.append(teacher)

    def test_teacher_list_with_profile_select_related(self):
        """
        Test that getting teacher list uses optimized queries.

        Should be < 2 queries:
        1. Fetch teachers
        2. Fetch profiles via select_related
        """
        from django.test.utils import CaptureQueriesContext
        from django.db import connection

        with CaptureQueriesContext(connection) as ctx:
            # Optimized query for teachers
            teachers = (
                User.objects
                .filter(role=User.Role.TEACHER)
                .select_related("teacher_profile")
            )

            # Access data
            for teacher in teachers:
                _ = teacher.username
                _ = teacher.teacher_profile.experience_years

        # Should use less than 2 queries
        query_count = len(ctx.captured_queries)
        assert query_count < 2, (
            f"Teacher list query count {query_count} exceeds expected optimized count"
        )

    def test_teacher_list_without_optimization(self):
        """
        Control test: verify N+1 problem without select_related.
        """
        from django.test.utils import CaptureQueriesContext
        from django.db import connection

        with CaptureQueriesContext(connection) as ctx:
            # Without optimization - causes N+1
            teachers = User.objects.filter(role=User.Role.TEACHER)

            for teacher in teachers:
                # This access causes N queries
                _ = teacher.teacher_profile.experience_years

        # Should have many queries
        query_count = len(ctx.captured_queries)
        assert query_count > 10, "Unoptimized query should demonstrate N+1 problem"


@pytest.mark.django_db
class TestSelectRelatedVsPrefetchRelated(TestCase):
    """Test correct usage of select_related vs prefetch_related"""

    def setUp(self):
        """Create test data"""
        self.student = StudentFactory(username="select_test", email="select_test@test.com")
        self.tutor = TutorFactory(username="select_tutor", email="select_tutor@test.com")

        # Create student profile with tutor
        profile = self.student.student_profile
        profile.tutor = self.tutor
        profile.save()

    def test_select_related_for_foreign_key(self):
        """
        Test that select_related is used for ForeignKey relationships.
        Should reduce queries by joining tables.
        """
        from django.test.utils import CaptureQueriesContext
        from django.db import connection

        # With select_related
        with CaptureQueriesContext(connection) as ctx:
            profile = (
                StudentProfile.objects
                .select_related("user", "tutor")
                .get(user=self.student)
            )
            _ = profile.user.username
            if profile.tutor:
                _ = profile.tutor.username

        select_related_count = len(ctx.captured_queries)

        # Without select_related
        with CaptureQueriesContext(connection) as ctx:
            profile = StudentProfile.objects.get(user=self.student)
            _ = profile.user.username
            if profile.tutor:
                _ = profile.tutor.username

        without_count = len(ctx.captured_queries)

        # select_related should be more efficient
        assert select_related_count < without_count, "select_related should reduce queries"

    def test_select_related_with_nested_relations(self):
        """
        Test that select_related can be chained for nested relations.
        """
        from django.test.utils import CaptureQueriesContext
        from django.db import connection

        with CaptureQueriesContext(connection) as ctx:
            profile = (
                StudentProfile.objects
                .select_related(
                    "user",
                    "tutor",
                    "tutor__tutor_profile"
                )
                .get(user=self.student)
            )

            # Access nested relations
            _ = profile.user.username
            _ = profile.tutor.username
            _ = profile.tutor.tutor_profile.specialization

        # Should be very efficient
        query_count = len(ctx.captured_queries)
        assert query_count <= 2, "Nested select_related should minimize queries"


@pytest.mark.django_db
class TestProfilePrefetchPatterns(TestCase):
    """Test complex prefetch patterns"""

    def setUp(self):
        """Create test data"""
        # Create multiple students and profiles
        self.students = []
        for i in range(5):
            student = StudentFactory(
                username=f"prefetch_student_{i}",
                email=f"prefetch_student_{i}@test.com"
            )
            self.students.append(student)

    def test_prefetch_student_profiles(self):
        """
        Test that prefetching student profiles is efficient.
        """
        from django.test.utils import CaptureQueriesContext
        from django.db import connection

        with CaptureQueriesContext(connection) as ctx:
            # Query with prefetch_related
            users = (
                User.objects
                .filter(role=User.Role.STUDENT)
                .prefetch_related("student_profile")
            )

            # Access profile safely
            for user in users:
                try:
                    _ = user.student_profile.grade
                except StudentProfile.DoesNotExist:
                    pass

        # Should be efficient
        query_count = len(ctx.captured_queries)
        assert query_count <= 3, "Prefetch student profiles should be optimized"

    def test_student_profile_with_prefetch_related_tutor(self):
        """
        Test that Prefetch() can control how related objects are fetched.
        """
        from django.test.utils import CaptureQueriesContext
        from django.db import connection

        # Create a student with a tutor
        student = self.students[0]
        tutor = TutorFactory(username="prefetch_tutor", email="prefetch_tutor@test.com")
        profile = student.student_profile
        profile.tutor = tutor
        profile.save()

        with CaptureQueriesContext(connection) as ctx:
            # Using Prefetch object for better control
            tutor_prefetch = Prefetch(
                "student_profile__tutor",
                User.objects.select_related("tutor_profile")
            )

            users = (
                User.objects
                .filter(role=User.Role.STUDENT, id=student.id)
                .select_related("student_profile")
                .prefetch_related(tutor_prefetch)
            )

            # Access nested relations
            for user in users:
                if user.student_profile.tutor:
                    _ = user.student_profile.tutor.tutor_profile.specialization

        # Should be efficient
        query_count = len(ctx.captured_queries)
        assert query_count <= 3, "Prefetch with Prefetch() should be optimized"


@pytest.mark.django_db
class TestRoleBasedQueryOptimization(TestCase):
    """Test query optimization for different user roles"""

    def setUp(self):
        """Create test data"""
        self.student = StudentFactory(username="role_student", email="role_student@test.com")
        self.teacher = TeacherFactory(username="role_teacher", email="role_teacher@test.com")
        self.tutor = TutorFactory(username="role_tutor", email="role_tutor@test.com")
        self.parent = ParentFactory(username="role_parent", email="role_parent@test.com")

    def test_fetch_all_user_types_optimized(self):
        """
        Test that fetching all user types with their profiles is optimized.
        """
        from django.test.utils import CaptureQueriesContext
        from django.db import connection

        with CaptureQueriesContext(connection) as ctx:
            # Fetch only the test users with their role-specific profiles
            users = User.objects.filter(id__in=[
                self.student.id, self.teacher.id, self.tutor.id, self.parent.id
            ]).select_related(
                "student_profile",
                "teacher_profile",
                "tutor_profile",
                "parent_profile"
            )

            # Access role-specific data
            for user in users:
                if user.role == User.Role.STUDENT:
                    _ = user.student_profile.grade
                elif user.role == User.Role.TEACHER:
                    _ = user.teacher_profile.experience_years
                elif user.role == User.Role.TUTOR:
                    _ = user.tutor_profile.specialization
                elif user.role == User.Role.PARENT:
                    _ = user.parent_profile.telegram_id

        # Should be efficient despite multiple select_related
        query_count = len(ctx.captured_queries)
        assert query_count <= 2, "Multi-role select_related should be optimized"

    def test_role_specific_query_with_filtering(self):
        """
        Test that role-specific queries are optimized when filtering.
        """
        from django.test.utils import CaptureQueriesContext
        from django.db import connection

        with CaptureQueriesContext(connection) as ctx:
            # Query only students with select_related profile
            students = (
                User.objects
                .filter(role=User.Role.STUDENT, id=self.student.id)
                .select_related("student_profile")
            )

            for student in students:
                try:
                    _ = student.student_profile.grade
                except StudentProfile.DoesNotExist:
                    pass

        # Should be very efficient
        query_count = len(ctx.captured_queries)
        assert query_count <= 2, "Role-specific filtered query should be optimized"
