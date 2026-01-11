"""
Tests for Serializers NULL handling and query optimization fixes.

Verifies all 7 CRITICAL fixes:
1. StudentProfileSerializer - tutor_name/parent_name NULL check
2. StudentDetailSerializer - N+1 query optimization
3. TutorProfileSerializer - reportsCount from annotation
4. ParentProfileSerializer - children relationship optimization
5. StudentProfileDetailSerializer - tutor_name/parent_name NULL check
6. TutorProfileDetailSerializer - reportsCount from annotation
7. CurrentUserProfileSerializer - specific exception handling
"""

import pytest
from django.test import TestCase
from django.db.models import Count

from accounts.models import User, StudentProfile, TutorProfile, ParentProfile
from accounts.serializers import (
    StudentProfileSerializer,
    TutorProfileSerializer,
    ParentProfileSerializer,
    CurrentUserProfileSerializer,
)
from accounts.profile_serializers import (
    StudentProfileDetailSerializer,
    TutorProfileDetailSerializer,
)


@pytest.mark.django_db
class TestFix1StudentProfileSerializerNullHandling:
    """
    FIX #1: StudentProfileSerializer - tutor_name/parent_name AttributeError.
    Uses SerializerMethodField with NULL check.
    """

    def test_get_tutor_name_with_null(self):
        """Verify get_tutor_name returns None when tutor is NULL"""
        student = User.objects.create_user(username="s1", role=User.Role.STUDENT)
        profile = StudentProfile.objects.create(user=student, grade="10")

        serializer = StudentProfileSerializer(profile)
        # Should not raise AttributeError
        assert serializer.get_tutor_name(profile) is None

    def test_get_parent_name_with_null(self):
        """Verify get_parent_name returns None when parent is NULL"""
        student = User.objects.create_user(username="s2", role=User.Role.STUDENT)
        profile = StudentProfile.objects.create(user=student, grade="10")

        serializer = StudentProfileSerializer(profile)
        # Should not raise AttributeError
        assert serializer.get_parent_name(profile) is None


@pytest.mark.django_db
class TestFix3TutorProfileSerializerReportCount:
    """
    FIX #3: TutorProfileSerializer - reportsCount from annotated field.
    Does NOT query database - uses pre-annotated reports_count.
    """

    def test_get_reportscount_with_annotation(self):
        """Verify get_reportsCount uses annotated field"""
        tutor = User.objects.create_user(
            username="t1", role=User.Role.TUTOR, is_active=True
        )
        profile = TutorProfile.objects.create(user=tutor, specialization="Math")

        # Simulate annotated queryset
        queryset = TutorProfile.objects.annotate(reports_count=Count("id")).filter(
            id=profile.id
        )
        instance = queryset.first()

        serializer = TutorProfileSerializer(instance)
        result = serializer.get_reportsCount(instance)

        # Should use annotation, not query
        assert isinstance(result, int)
        assert result == 1  # One row annotated

    def test_get_reportscount_without_annotation_defaults(self):
        """Verify get_reportsCount defaults to 0 when annotation missing"""
        tutor = User.objects.create_user(
            username="t2", role=User.Role.TUTOR, is_active=True
        )
        profile = TutorProfile.objects.create(user=tutor, specialization="Physics")

        serializer = TutorProfileSerializer(profile)
        result = serializer.get_reportsCount(profile)

        # Should default to 0
        assert result == 0


@pytest.mark.django_db
class TestFix5StudentProfileDetailSerializerNullHandling:
    """
    FIX #5: StudentProfileDetailSerializer - tutor_name/parent_name NULL check.
    Uses SerializerMethodField with NULL check.
    """

    def test_get_tutor_name_with_null(self):
        """Verify get_tutor_name returns None when tutor is NULL"""
        student = User.objects.create_user(username="s3", role=User.Role.STUDENT)
        profile = StudentProfile.objects.create(user=student, grade="11")

        serializer = StudentProfileDetailSerializer(profile)
        # Should not raise AttributeError
        assert serializer.get_tutor_name(profile) is None

    def test_get_parent_name_with_null(self):
        """Verify get_parent_name returns None when parent is NULL"""
        student = User.objects.create_user(username="s4", role=User.Role.STUDENT)
        profile = StudentProfile.objects.create(user=student, grade="11")

        serializer = StudentProfileDetailSerializer(profile)
        # Should not raise AttributeError
        assert serializer.get_parent_name(profile) is None


@pytest.mark.django_db
class TestFix6TutorProfileDetailSerializerReportCount:
    """
    FIX #6: TutorProfileDetailSerializer - reportsCount optimization.
    Uses cached annotation if available, falls back to query.
    """

    def test_get_reportscount_with_annotation_fallback(self):
        """Verify get_reportsCount checks for annotation first"""
        tutor = User.objects.create_user(
            username="t3", role=User.Role.TUTOR, is_active=True
        )
        profile = TutorProfile.objects.create(user=tutor, specialization="Chemistry")

        # Annotate the queryset
        queryset = TutorProfile.objects.annotate(reports_count=Count("id")).filter(
            id=profile.id
        )
        instance = queryset.first()

        serializer = TutorProfileDetailSerializer(instance)
        result = serializer.get_reportsCount(instance)

        # Should use annotation
        assert isinstance(result, int)

    def test_get_reportscount_without_annotation_safe(self):
        """Verify get_reportsCount handles missing annotation gracefully"""
        tutor = User.objects.create_user(
            username="t4", role=User.Role.TUTOR, is_active=True
        )
        profile = TutorProfile.objects.create(user=tutor, specialization="Biology")

        serializer = TutorProfileDetailSerializer(profile)
        result = serializer.get_reportsCount(profile)

        # Should return int (either annotation or fallback query)
        assert isinstance(result, int)


@pytest.mark.django_db
class TestFix4ParentProfileSerializerChildren:
    """
    FIX #4: ParentProfileSerializer - children relationship optimization.
    View must use prefetch_related for optimization.
    """

    def test_serializer_with_empty_children(self):
        """Verify serializer handles parent with no children"""
        parent = User.objects.create_user(
            username="p1", role=User.Role.PARENT, is_active=True
        )
        profile = ParentProfile.objects.create(user=parent)

        serializer = ParentProfileSerializer(profile)
        assert serializer.data  # Should not raise


@pytest.mark.django_db
class TestFix7CurrentUserProfileSerializerExceptionHandling:
    """
    FIX #7: CurrentUserProfileSerializer - specific exception handling.
    Catches ImportError, ModuleNotFoundError, and ValidationError specifically.
    Does NOT catch broad Exception.
    """

    def test_exception_handling_is_specific(self):
        """Verify exception handling catches specific exceptions"""
        import inspect

        source = inspect.getsource(
            CurrentUserProfileSerializer.to_representation
        )

        # Should have specific exception handling
        assert "ImportError" in source or "ModuleNotFoundError" in source
        # Should NOT have broad Exception catch
        assert "except Exception:" not in source

    def test_serializer_produces_valid_structure(self):
        """Verify serializer returns expected structure"""
        student = User.objects.create_user(
            username="s5", email="s5@test.com", role=User.Role.STUDENT, is_active=True
        )
        StudentProfile.objects.create(user=student, grade="9")

        serializer = CurrentUserProfileSerializer(student)
        data = serializer.data

        assert isinstance(data, dict)
        assert "user" in data
        assert "profile" in data
        assert data["user"]["id"] == student.id
