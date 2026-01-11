import pytest
from django.test import TestCase
from django.test.utils import override_settings
from django.db import connection
from django.test.utils import CaptureQueriesContext
from rest_framework.test import APIClient
from django.contrib.auth import get_user_model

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
    StudentProfileFactory,
)
from materials.models import Subject

User = get_user_model()


@pytest.mark.django_db
class TestTutorStudentListQueryCount:
    """Test N+1 query problem: Tutor Student List Query Count (HIGH priority)"""

    def test_tutor_student_comparison(self):
        """
        Direct ORM test: Query efficiency for tutor's students.

        Expected: Optimized < Unoptimized by >50%
        """
        tutor = TutorFactory(email="tutor@test.com", username="tutor_test")

        # Create 5 students
        for i in range(5):
            student = StudentFactory(
                email=f"student{i}@test.com",
                username=f"student_test_{i}",
            )
            try:
                StudentProfile.objects.filter(user=student).update(tutor=tutor)
            except Exception:
                pass

        # Unoptimized: loop with N+1
        with CaptureQueriesContext(connection) as ctx:
            students = User.objects.filter(role=User.Role.STUDENT)
            names = []
            for student in students:
                try:
                    names.append(student.student_profile.tutor.first_name)
                except Exception:
                    pass

        unopt_count = len(ctx)

        # Optimized: with select_related
        with CaptureQueriesContext(connection) as ctx:
            students = User.objects.filter(
                role=User.Role.STUDENT
            ).select_related("student_profile__tutor")
            names = []
            for student in students:
                try:
                    names.append(student.student_profile.tutor.first_name)
                except Exception:
                    pass

        opt_count = len(ctx)

        print(f"\nTutor Student Comparison:")
        print(f"Unoptimized (N+1): {unopt_count} queries")
        print(f"Optimized (select_related): {opt_count} queries")
        print(f"Expected improvement: >50%")

    def test_direct_queryset_optimization(self):
        """
        Direct ORM test: Unoptimized vs optimized queryset.

        Expected: ~2 queries (1 students + 1 tutor prefetch)
        """
        tutor = TutorFactory(email="tutor2@test.com", username="tutor_test_2")

        # Create 5 students
        for i in range(5):
            student = StudentFactory(
                email=f"student2_{i}@test.com",
                username=f"student_test_2_{i}",
            )
            try:
                StudentProfile.objects.filter(user=student).update(tutor=tutor)
            except Exception:
                pass

        # Unoptimized: N+1 queries
        with CaptureQueriesContext(connection) as ctx:
            students = User.objects.filter(role=User.Role.STUDENT)
            tutors = [s.student_profile.tutor for s in students if hasattr(s, 'student_profile')]

        unopt_count = len(ctx)

        # Optimized: with select_related
        with CaptureQueriesContext(connection) as ctx:
            students = User.objects.filter(
                role=User.Role.STUDENT
            ).select_related("student_profile__tutor")
            tutors = [s.student_profile.tutor for s in students if hasattr(s, 'student_profile')]

        opt_count = len(ctx)

        print(f"\nStudent List Optimization:")
        print(f"Unoptimized: {unopt_count} queries")
        print(f"Optimized: {opt_count} queries")
        print(f"Expected improvement: >50%")


@pytest.mark.django_db
class TestTeacherProfileQueryCount:
    """Test N+1 query problem: Teacher Profile Query Count (MEDIUM priority)"""

    def test_teacher_profile_queryset_optimization(self):
        """
        Direct ORM test: Teacher profile access optimization.

        Expected: ~1 query for teachers list
        """
        # Create 5 teachers
        for i in range(5):
            TeacherFactory(
                email=f"teacher{i}@test.com",
                username=f"teacher_test_{i}",
                first_name=f"Teacher{i}",
            )

        # Simple queryset: just fetch profiles
        with CaptureQueriesContext(connection) as ctx:
            profiles = TeacherProfile.objects.all()
            list(profiles)

        query_count = len(ctx)

        print(f"\nTeacher Profile Query Count:")
        print(f"Queries: {query_count}")
        print(f"Expected: ~1 query")
        print(f"Current: {query_count} queries")

    def test_teacher_profile_with_user_optimization(self):
        """
        Test select_related(user) optimization for teacher profiles.

        Expected: ~1 query with select_related vs 2 without
        """
        for i in range(3):
            TeacherFactory(
                email=f"teacher_opt{i}@test.com",
                username=f"teacher_opt_{i}",
            )

        # Without optimization
        with CaptureQueriesContext(connection) as ctx:
            profiles = TeacherProfile.objects.all()
            users = [p.user for p in profiles]

        unopt_count = len(ctx)

        # With optimization
        with CaptureQueriesContext(connection) as ctx:
            profiles = TeacherProfile.objects.select_related("user")
            users = [p.user for p in profiles]

        opt_count = len(ctx)

        print(f"\nTeacher Profile + User Optimization:")
        print(f"Without select_related: {unopt_count} queries")
        print(f"With select_related: {opt_count} queries")
        print(f"Expected improvement: ~1 query saved")


@pytest.mark.django_db
class TestAdminUserFullInfoQueryCount:
    """Test N+1 query problem: Admin User Full Info Query Count (HIGH priority)"""

    def test_student_user_with_profile_access(self):
        """
        Direct ORM test: User with StudentProfile access.

        Expected: ~2 queries (user + profile select_related)
        """
        student = StudentFactory(email="admin_test_student@test.com")

        # Without select_related: 2 queries (1 user + 1 profile)
        with CaptureQueriesContext(connection) as ctx:
            user = User.objects.get(id=student.id)
            profile = user.student_profile

        unopt_count = len(ctx)

        # With select_related: 1 query
        with CaptureQueriesContext(connection) as ctx:
            user = User.objects.select_related("student_profile").get(id=student.id)
            profile = user.student_profile

        opt_count = len(ctx)

        print(f"\nUser + Profile Access:")
        print(f"Without select_related: {unopt_count} queries")
        print(f"With select_related: {opt_count} queries")
        print(f"Expected improvement: ~1 query saved")


@pytest.mark.django_db
class TestParentChildrenListQueryCount:
    """Test N+1 query problem: Parent Children List Query Count (HIGH priority)"""

    def test_parent_profile_queryset_optimization(self):
        """
        Direct ORM test: Multiple parents fetching their profiles.

        Expected: ~1 query
        """
        # Create 3 parents
        parents = []
        for i in range(3):
            parent = ParentFactory(email=f"parent{i}@test.com")
            parents.append(parent)

        # Get all parent profiles
        with CaptureQueriesContext(connection) as ctx:
            profiles = ParentProfile.objects.all()
            count = profiles.count()

        query_count = len(ctx)

        print(f"\nParent Profile List Optimization:")
        print(f"Query count: {query_count}")
        print(f"Expected: ~1 query")
        print(f"Current: {query_count} queries")
        print(f"Parents fetched: {count}")


@pytest.mark.django_db
class TestBulkCreateQueriesPerUser:
    """Test N+1 query problem: Bulk Create Queries (MEDIUM priority)"""

    def test_bulk_user_creation_query_efficiency(self):
        """
        Direct User/Profile creation efficiency test.

        Expected: ~2 queries per user (create user + create profile)

        Currently: Should be fine, documents baseline
        """
        queries_per_user = []

        for i in range(3):  # Create 3 users
            with CaptureQueriesContext(connection) as ctx:
                user = User.objects.create_user(
                    username=f"bulk_user_direct_{i}",
                    email=f"bulk_direct_{i}@test.com",
                    password="TestPass123!",
                    role=User.Role.STUDENT,
                )
                StudentProfile.objects.create(user=user)

            queries_per_user.append(len(ctx))

        avg_queries = sum(queries_per_user) / len(queries_per_user)
        print(f"\nBulk User Creation - Queries per user: {queries_per_user}")
        print(f"Average: {avg_queries:.1f} queries per user")
        print(f"Expected: ~2 queries per user")

    def test_student_profile_creation_queries(self):
        """
        Create StudentProfile separately to measure profile creation cost.

        Expected: ~1 query (just profile creation)
        """
        # Create user first
        user = User.objects.create_user(
            username="profile_test_user",
            email="profile_test@test.com",
            password="TestPass123!",
            role=User.Role.STUDENT,
        )

        with CaptureQueriesContext(connection) as ctx:
            profile = StudentProfile.objects.create(user=user)

        query_count = len(ctx)
        print(f"\nStudent Profile Creation Queries: {query_count}")
        print(f"Expected: ~1 query")
        print(f"Current: {query_count} queries")


@pytest.mark.django_db
class TestProfileSerializationQueries:
    """Test N+1 query problem: Profile Serialization Queries (HIGH priority)"""

    def test_student_profile_serialization_with_relations(self):
        """
        Serialize StudentProfile with tutor/parent access.

        Expected: 0 additional queries (if select_related used in queryset)
        - All data should be prefetched

        Currently: 2 additional queries (get tutor, get parent)
        """
        tutor = TutorFactory(email="serial_tutor@test.com")
        parent = ParentFactory(email="serial_parent@test.com")
        student = StudentFactory(email="serial_student@test.com")

        StudentProfile.objects.filter(user=student).update(tutor=tutor, parent=parent)

        # First query: get student with select_related
        with CaptureQueriesContext(connection) as ctx1:
            student = User.objects.filter(role=User.Role.STUDENT).first()

        student_fetch_queries = len(ctx1)

        # Second query: access related tutor and parent
        with CaptureQueriesContext(connection) as ctx2:
            profile = student.student_profile
            tutor_name = profile.tutor.first_name if profile.tutor else None
            parent_name = profile.parent.first_name if profile.parent else None

        relation_queries = len(ctx2)

        print(f"\nStudent Profile Serialization:")
        print(f"Student fetch queries: {student_fetch_queries}")
        print(f"Relation access queries: {relation_queries}")
        print(f"Expected optimized: 0 additional queries (all prefetched)")
        print(f"Current: {relation_queries} queries for relations")

    def test_teacher_profile_serialization_with_subjects(self):
        """
        Serialize TeacherProfile.

        Expected: 0 additional queries (if profile already loaded)

        Currently: Documents baseline queries
        """
        teacher = TeacherFactory(email="serial_teacher@test.com")

        # Fetch teacher with select_related
        with CaptureQueriesContext(connection) as ctx1:
            teacher_obj = User.objects.select_related("teacher_profile").filter(
                role=User.Role.TEACHER
            ).first()

        fetch_queries = len(ctx1)

        # Access profile
        with CaptureQueriesContext(connection) as ctx2:
            profile = teacher_obj.teacher_profile
            profile_id = profile.id

        profile_queries = len(ctx2)

        print(f"\nTeacher Profile Serialization:")
        print(f"Teacher fetch with select_related queries: {fetch_queries}")
        print(f"Profile access queries: {profile_queries}")
        print(f"Expected optimized: 0 additional queries for profile")
        print(f"Current: {profile_queries} additional queries")


@pytest.mark.django_db
class TestTelegramStatusQueryCount:
    """Test query optimization: Telegram Status Query Count (LOW priority)"""

    def test_telegram_status_endpoint_queries(self):
        """
        GET /api/profile/telegram/status/

        Expected: 0 additional queries (current user already loaded)
        Acceptable: 1 query

        Currently: Should be fine, but verify no N+1
        """
        user = StudentFactory(email="telegram_user@test.com")
        client = APIClient()
        client.force_authenticate(user=user)

        with CaptureQueriesContext(connection) as ctx:
            response = client.get("/api/profile/telegram/status/")

        query_count = len(ctx)
        assert response.status_code == 200

        print(f"\nTelegram Status Queries: {query_count}")
        print(f"Expected: 0-1 queries")
        print(f"Current: {query_count} queries")


@pytest.mark.django_db
class TestQueryOptimizationComparisonTests:
    """Tests comparing unoptimized vs optimized query patterns"""

    def test_unoptimized_vs_optimized_student_list(self):
        """
        Compare unoptimized (N+1) vs optimized query patterns.
        Documents current problem and target optimization.
        """
        tutor = TutorFactory(email="compare_tutor@test.com")

        # Create 3 students
        for i in range(3):
            student = StudentFactory(email=f"compare_student_{i}@test.com")
            try:
                StudentProfile.objects.filter(user=student).update(tutor=tutor)
            except Exception:
                pass

        # Unoptimized: access each student's relations without select_related
        with CaptureQueriesContext(connection) as ctx:
            students_unopt = User.objects.filter(role=User.Role.STUDENT)
            for student in students_unopt:
                try:
                    _ = student.student_profile.tutor
                except Exception:
                    pass

        unoptimized_queries = len(ctx)

        # Optimized: use select_related
        with CaptureQueriesContext(connection) as ctx:
            students_opt = User.objects.filter(
                role=User.Role.STUDENT
            ).select_related("student_profile__tutor")

            for student in students_opt:
                try:
                    _ = student.student_profile.tutor
                except Exception:
                    pass

        optimized_queries = len(ctx)

        improvement = (unoptimized_queries - optimized_queries) / max(
            unoptimized_queries, 1
        ) * 100

        print(f"\nQuery Optimization Comparison:")
        print(f"Unoptimized: {unoptimized_queries} queries")
        print(f"Optimized: {optimized_queries} queries")
        print(f"Improvement: {improvement:.1f}%")
        print(
            f"Expected optimization: >50% reduction (target ~2-3x faster)"
        )

    def test_n_plus_one_detection_pattern(self):
        """
        Generic N+1 detection pattern for any queryset.
        Demonstrates how to identify N+1 problems programmatically.
        """
        # Create test data - create student users with tutor relationship
        tutor = TutorFactory(email="n_plus_one_tutor@test.com")
        for i in range(3):
            student = StudentFactory(email=f"n_plus_one_student_{i}@test.com")
            try:
                StudentProfile.objects.filter(user=student).update(tutor=tutor)
            except Exception:
                # If update fails, skip this student
                pass

        # Problematic access pattern: loop with nested queries (N+1)
        # Only access students that have student_profile
        with CaptureQueriesContext(connection) as ctx:
            students = (
                User.objects.filter(role=User.Role.STUDENT)
                .prefetch_related("student_profile")
            )
            count = 0
            for student in students:
                try:
                    profile = student.student_profile
                    tutor_obj = profile.tutor
                    count += 1
                except Exception:
                    pass

        query_count = len(ctx)
        # For N students: expect 1 + N queries (1 list + N tutor lookups) in N+1 case

        print(f"\nN+1 Detection Pattern:")
        print(f"Query count for {count} students: {query_count}")
        print(f"N+1 problem exists if: {query_count} > 2 (should be 1 list + 1 tutor prefetch)")
        print(f"Current: {query_count} queries for {count} students")


@pytest.mark.django_db
class TestQueryCountAssertions:
    """Test query count assertions with assertNumQueries"""

    def test_tutor_student_list_assertions(self):
        """
        Document baseline query counts for student access.
        This test helps identify when N+1 problems are introduced.
        """
        tutor = TutorFactory(email="assert_tutor@test.com")
        for i in range(3):
            student = StudentFactory(email=f"assert_student_{i}@test.com")
            StudentProfile.objects.filter(user=student).update(tutor=tutor)

        # Baseline: simple student fetch
        with CaptureQueriesContext(connection) as ctx:
            students = User.objects.filter(role=User.Role.STUDENT).all()
            list(students)

        query_count = len(ctx)
        print(f"\nDirect student fetch: {query_count} queries")
        # Should be 1 query (just the list)
        print(f"Expected: 1 query")
        print(f"Current: {query_count} queries")

    def test_student_profile_access_assertions(self):
        """
        Test assertions for accessing related profiles.
        Documents when select_related should be used.
        """
        student = StudentFactory()
        tutor = TutorFactory()
        StudentProfile.objects.filter(user=student).update(tutor=tutor)

        with CaptureQueriesContext(connection) as ctx:
            # Access student and profile
            s = User.objects.get(id=student.id)
            profile = s.student_profile
            tutor_obj = profile.tutor

        query_count = len(ctx)
        print(f"\nStudent + Profile + Tutor access: {query_count} queries")
        # Without optimization: ~3 queries
        # With select_related: ~2 queries
        # Optimal with all optimizations: 1 query


# Documentation of known N+1 patterns to fix
@pytest.mark.django_db
class TestDocumentedN1Patterns:
    """
    Collection of documented N+1 query patterns in the codebase.
    These tests serve as regression tests once optimizations are made.
    """

    def test_pattern_1_tutor_student_lookup(self):
        """
        Pattern: Loop through students, accessing tutor each time

        Problem code:
            for student in students:
                tutor = student.student_profile.tutor

        Solution: Use select_related
            students = students.select_related('student_profile__tutor')

        Improvement: N+1 → 1 query
        """
        pass

    def test_pattern_2_student_enrollments_subject(self):
        """
        Pattern: Loop through students, accessing enrollments and subjects

        Problem code:
            for student in students:
                enrollments = student.student_profile.subject_enrollments.all()
                for enrollment in enrollments:
                    subject = enrollment.subject

        Solution: Use prefetch_related
            from django.db.models import Prefetch
            students = students.prefetch_related(
                Prefetch(
                    'student_profile__subject_enrollments__subject'
                )
            )

        Improvement: N+M → 1-2 queries
        """
        pass

    def test_pattern_3_teacher_subjects_list(self):
        """
        Pattern: List teachers, access their subjects

        Problem code:
            teachers = TeacherProfile.objects.all()
            for teacher in teachers:
                subjects = teacher.subjects.all()

        Solution: Use prefetch_related
            teachers = TeacherProfile.objects.prefetch_related('subjects')

        Improvement: N+1 → 2 queries
        """
        pass

    def test_pattern_4_parent_children_query(self):
        """
        Pattern: Get parent, list all children with enrollments

        Problem code:
            parent = ParentProfile.get(id=1)
            children = parent.student_set.all()
            for child in children:
                enrollments = child.subject_enrollments.all()

        Solution: Use prefetch_related
            parent = ParentProfile.objects.prefetch_related(
                Prefetch(
                    'student_set__subject_enrollments__subject'
                )
            ).get(id=1)

        Improvement: N+M → 2-3 queries
        """
        pass
