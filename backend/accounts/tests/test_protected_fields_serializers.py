"""
Tests for protected fields in serializers.

Tests verify that serializers properly reject attempts to override protected fields
like role, email, is_active, is_staff, is_superuser during user/profile creation.
"""
import pytest
from rest_framework.test import APIRequestFactory
from rest_framework import serializers
from django.contrib.auth import get_user_model

from accounts.serializers import (
    StudentCreateSerializer,
    ParentCreateSerializer,
    UserCreateSerializer,
)
from accounts.tutor_serializers import TutorStudentCreateSerializer
from faker import Faker

User = get_user_model()
fake = Faker()


@pytest.mark.django_db
class TestStudentCreateSerializerProtectedFields:
    """Tests that StudentCreateSerializer rejects override of protected fields"""

    def test_student_create_rejects_role_override(self):
        """StudentCreateSerializer should reject 'role' field in request data"""
        data = {
            "email": fake.email(),
            "first_name": fake.first_name(),
            "last_name": fake.last_name(),
            "grade": "10",
            "role": "admin",  # Try to override role
        }
        serializer = StudentCreateSerializer(data=data)
        assert not serializer.is_valid()
        assert "role" in serializer.errors
        assert "защищено" in str(serializer.errors["role"][0]).lower()

    def test_student_create_rejects_is_active_override(self):
        """StudentCreateSerializer should reject 'is_active' field in request data"""
        data = {
            "email": fake.email(),
            "first_name": fake.first_name(),
            "last_name": fake.last_name(),
            "grade": "10",
            "is_active": False,  # Try to override is_active
        }
        serializer = StudentCreateSerializer(data=data)
        assert not serializer.is_valid()
        assert "is_active" in serializer.errors

    def test_student_create_rejects_is_staff_override(self):
        """StudentCreateSerializer should reject 'is_staff' field in request data"""
        data = {
            "email": fake.email(),
            "first_name": fake.first_name(),
            "last_name": fake.last_name(),
            "grade": "10",
            "is_staff": True,  # Try to override is_staff
        }
        serializer = StudentCreateSerializer(data=data)
        assert not serializer.is_valid()
        assert "is_staff" in serializer.errors

    def test_student_create_rejects_is_superuser_override(self):
        """StudentCreateSerializer should reject 'is_superuser' field in request data"""
        data = {
            "email": fake.email(),
            "first_name": fake.first_name(),
            "last_name": fake.last_name(),
            "grade": "10",
            "is_superuser": True,  # Try to override is_superuser
        }
        serializer = StudentCreateSerializer(data=data)
        assert not serializer.is_valid()
        assert "is_superuser" in serializer.errors

    def test_student_create_accepts_valid_data(self):
        """StudentCreateSerializer should accept valid data without protected fields"""
        data = {
            "email": fake.email(),
            "first_name": fake.first_name(),
            "last_name": fake.last_name(),
            "grade": "10",
            "phone": "+79998887766",
        }
        serializer = StudentCreateSerializer(data=data)
        assert serializer.is_valid()
        assert not serializer.errors


@pytest.mark.django_db
class TestParentCreateSerializerProtectedFields:
    """Tests that ParentCreateSerializer rejects override of protected fields"""

    def test_parent_create_rejects_role_override(self):
        """ParentCreateSerializer should reject 'role' field in request data"""
        data = {
            "email": fake.email(),
            "first_name": fake.first_name(),
            "last_name": fake.last_name(),
            "role": "admin",  # Try to override role
        }
        serializer = ParentCreateSerializer(data=data)
        assert not serializer.is_valid()
        assert "role" in serializer.errors
        assert "защищено" in str(serializer.errors["role"][0]).lower()

    def test_parent_create_rejects_is_active_override(self):
        """ParentCreateSerializer should reject 'is_active' field in request data"""
        data = {
            "email": fake.email(),
            "first_name": fake.first_name(),
            "last_name": fake.last_name(),
            "is_active": False,  # Try to override is_active
        }
        serializer = ParentCreateSerializer(data=data)
        assert not serializer.is_valid()
        assert "is_active" in serializer.errors

    def test_parent_create_rejects_is_staff_override(self):
        """ParentCreateSerializer should reject 'is_staff' field in request data"""
        data = {
            "email": fake.email(),
            "first_name": fake.first_name(),
            "last_name": fake.last_name(),
            "is_staff": True,  # Try to override is_staff
        }
        serializer = ParentCreateSerializer(data=data)
        assert not serializer.is_valid()
        assert "is_staff" in serializer.errors

    def test_parent_create_rejects_is_superuser_override(self):
        """ParentCreateSerializer should reject 'is_superuser' field in request data"""
        data = {
            "email": fake.email(),
            "first_name": fake.first_name(),
            "last_name": fake.last_name(),
            "is_superuser": True,  # Try to override is_superuser
        }
        serializer = ParentCreateSerializer(data=data)
        assert not serializer.is_valid()
        assert "is_superuser" in serializer.errors

    def test_parent_create_accepts_valid_data(self):
        """ParentCreateSerializer should accept valid data without protected fields"""
        data = {
            "email": fake.email(),
            "first_name": fake.first_name(),
            "last_name": fake.last_name(),
            "phone": "+79998887766",
        }
        serializer = ParentCreateSerializer(data=data)
        assert serializer.is_valid()
        assert not serializer.errors


@pytest.mark.django_db
class TestUserCreateSerializerProtectedFields:
    """Tests that UserCreateSerializer rejects override of protected fields"""

    def test_user_create_rejects_is_active_override(self):
        """UserCreateSerializer should reject 'is_active' field in request data"""
        data = {
            "email": fake.email(),
            "first_name": fake.first_name(),
            "last_name": fake.last_name(),
            "role": "student",
            "grade": "10",
            "is_active": False,  # Try to override is_active
        }
        serializer = UserCreateSerializer(data=data)
        assert not serializer.is_valid()
        assert "is_active" in serializer.errors
        assert "защищено" in str(serializer.errors["is_active"][0]).lower()

    def test_user_create_rejects_is_staff_override(self):
        """UserCreateSerializer should reject 'is_staff' field in request data"""
        data = {
            "email": fake.email(),
            "first_name": fake.first_name(),
            "last_name": fake.last_name(),
            "role": "teacher",
            "is_staff": True,  # Try to override is_staff
        }
        serializer = UserCreateSerializer(data=data)
        assert not serializer.is_valid()
        assert "is_staff" in serializer.errors

    def test_user_create_rejects_is_superuser_override(self):
        """UserCreateSerializer should reject 'is_superuser' field in request data"""
        data = {
            "email": fake.email(),
            "first_name": fake.first_name(),
            "last_name": fake.last_name(),
            "role": "tutor",
            "specialization": "Math",
            "is_superuser": True,  # Try to override is_superuser
        }
        serializer = UserCreateSerializer(data=data)
        assert not serializer.is_valid()
        assert "is_superuser" in serializer.errors

    def test_user_create_accepts_valid_role(self):
        """UserCreateSerializer should accept valid role (role is required field)"""
        data = {
            "email": fake.email(),
            "first_name": fake.first_name(),
            "last_name": fake.last_name(),
            "role": "student",
            "grade": "10",
        }
        serializer = UserCreateSerializer(data=data)
        assert serializer.is_valid()
        assert not serializer.errors

    def test_user_create_accepts_valid_data(self):
        """UserCreateSerializer should accept valid data without protected fields"""
        data = {
            "email": fake.email(),
            "first_name": fake.first_name(),
            "last_name": fake.last_name(),
            "role": "teacher",
            "phone": "+79998887766",
        }
        serializer = UserCreateSerializer(data=data)
        assert serializer.is_valid()
        assert not serializer.errors


@pytest.mark.django_db
class TestTutorStudentCreateSerializerProtectedFields:
    """Tests that TutorStudentCreateSerializer rejects override of protected fields"""

    def test_tutor_student_create_rejects_role_override(self):
        """TutorStudentCreateSerializer should reject 'role' field in request data"""
        data = {
            "first_name": fake.first_name(),
            "last_name": fake.last_name(),
            "grade": "10",
            "parent_first_name": fake.first_name(),
            "parent_last_name": fake.last_name(),
            "role": "admin",  # Try to override role
        }
        serializer = TutorStudentCreateSerializer(data=data)
        assert not serializer.is_valid()
        assert "role" in serializer.errors
        assert "защищено" in str(serializer.errors["role"][0]).lower()

    def test_tutor_student_create_rejects_email_override(self):
        """TutorStudentCreateSerializer should reject 'email' field in request data"""
        data = {
            "first_name": fake.first_name(),
            "last_name": fake.last_name(),
            "grade": "10",
            "parent_first_name": fake.first_name(),
            "parent_last_name": fake.last_name(),
            "email": fake.email(),  # Try to override email
        }
        serializer = TutorStudentCreateSerializer(data=data)
        assert not serializer.is_valid()
        assert "email" in serializer.errors

    def test_tutor_student_create_rejects_is_active_override(self):
        """TutorStudentCreateSerializer should reject 'is_active' field in request data"""
        data = {
            "first_name": fake.first_name(),
            "last_name": fake.last_name(),
            "grade": "10",
            "parent_first_name": fake.first_name(),
            "parent_last_name": fake.last_name(),
            "is_active": False,  # Try to override is_active
        }
        serializer = TutorStudentCreateSerializer(data=data)
        assert not serializer.is_valid()
        assert "is_active" in serializer.errors

    def test_tutor_student_create_accepts_valid_data(self):
        """TutorStudentCreateSerializer should accept valid data without protected fields"""
        data = {
            "first_name": fake.first_name(),
            "last_name": fake.last_name(),
            "grade": "10",
            "parent_first_name": fake.first_name(),
            "parent_last_name": fake.last_name(),
        }
        serializer = TutorStudentCreateSerializer(data=data)
        assert serializer.is_valid()
        assert not serializer.errors
