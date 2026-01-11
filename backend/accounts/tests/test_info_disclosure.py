import pytest
from django.test import TestCase
from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase
from uuid import uuid4

from accounts.models import StudentProfile, TutorProfile, ParentProfile, User
from accounts.serializers import StudentProfileSerializer

User = get_user_model()


class InformationDisclosureTestCase(TestCase):
    """Test M12: Information Disclosure - Serializers"""

    def setUp(self):
        """Create test users and profiles"""
        uid = str(uuid4())[:8]
        self.student_user = User.objects.create_user(
            username=f"student_{uid}",
            email=f"student_{uid}@example.com",
            password="testpass123",
            role=User.Role.STUDENT,
            first_name="John",
            last_name="Student",
        )

        uid2 = str(uuid4())[:8]
        self.active_tutor = User.objects.create_user(
            username=f"tutor_active_{uid2}",
            email=f"tutor_active_{uid2}@example.com",
            password="testpass123",
            role=User.Role.TUTOR,
            first_name="Active",
            last_name="Tutor",
            is_active=True,
        )

        uid3 = str(uuid4())[:8]
        self.inactive_tutor = User.objects.create_user(
            username=f"tutor_inactive_{uid3}",
            email=f"tutor_inactive_{uid3}@example.com",
            password="testpass123",
            role=User.Role.TUTOR,
            first_name="Inactive",
            last_name="Tutor",
            is_active=False,
        )

        uid4 = str(uuid4())[:8]
        self.active_parent = User.objects.create_user(
            username=f"parent_active_{uid4}",
            email=f"parent_active_{uid4}@example.com",
            password="testpass123",
            role=User.Role.PARENT,
            first_name="Active",
            last_name="Parent",
            is_active=True,
        )

        uid5 = str(uuid4())[:8]
        self.inactive_parent = User.objects.create_user(
            username=f"parent_inactive_{uid5}",
            email=f"parent_inactive_{uid5}@example.com",
            password="testpass123",
            role=User.Role.PARENT,
            first_name="Inactive",
            last_name="Parent",
            is_active=False,
        )

        self.student_profile = StudentProfile.objects.create(
            user=self.student_user,
            grade=10,
            goal="Улучшить оценки",
        )

    def test_inactive_tutor_name_not_exposed(self):
        """Test that inactive tutor names are NOT exposed in serializer"""
        self.student_profile.tutor = self.inactive_tutor
        self.student_profile.save()

        serializer = StudentProfileSerializer(self.student_profile)
        data = serializer.data

        # tutor_name should be None (hidden) for inactive tutor
        self.assertIsNone(data["tutor_name"])

    def test_active_tutor_name_exposed(self):
        """Test that active tutor names ARE exposed in serializer"""
        self.student_profile.tutor = self.active_tutor
        self.student_profile.save()

        serializer = StudentProfileSerializer(self.student_profile)
        data = serializer.data

        # tutor_name should be visible for active tutor
        expected_name = f"{self.active_tutor.first_name} {self.active_tutor.last_name}"
        self.assertEqual(data["tutor_name"], expected_name)

    def test_inactive_parent_name_not_exposed(self):
        """Test that inactive parent names are NOT exposed in serializer"""
        self.student_profile.parent = self.inactive_parent
        self.student_profile.save()

        serializer = StudentProfileSerializer(self.student_profile)
        data = serializer.data

        # parent_name should be None (hidden) for inactive parent
        self.assertIsNone(data["parent_name"])

    def test_active_parent_name_exposed(self):
        """Test that active parent names ARE exposed in serializer"""
        self.student_profile.parent = self.active_parent
        self.student_profile.save()

        serializer = StudentProfileSerializer(self.student_profile)
        data = serializer.data

        # parent_name should be visible for active parent
        expected_name = f"{self.active_parent.first_name} {self.active_parent.last_name}"
        self.assertEqual(data["parent_name"], expected_name)

    def test_tutor_null_returns_none(self):
        """Test that NULL tutor returns None for tutor_name"""
        self.student_profile.tutor = None
        self.student_profile.save()

        serializer = StudentProfileSerializer(self.student_profile)
        data = serializer.data

        # tutor_name should be None when tutor is NULL
        self.assertIsNone(data["tutor_name"])

    def test_parent_null_returns_none(self):
        """Test that NULL parent returns None for parent_name"""
        self.student_profile.parent = None
        self.student_profile.save()

        serializer = StudentProfileSerializer(self.student_profile)
        data = serializer.data

        # parent_name should be None when parent is NULL
        self.assertIsNone(data["parent_name"])

    def test_tutor_with_wrong_role_not_exposed(self):
        """Test that users with incorrect role are not exposed (security check)"""
        uid6 = str(uuid4())[:8]
        wrong_role_user = User.objects.create_user(
            username=f"wrong_role_user_{uid6}",
            email=f"wrong_{uid6}@example.com",
            password="testpass123",
            role=User.Role.PARENT,  # Parent instead of Tutor
            first_name="Wrong",
            last_name="Role",
            is_active=True,
        )
        self.student_profile.tutor = wrong_role_user
        self.student_profile.save()

        serializer = StudentProfileSerializer(self.student_profile)
        data = serializer.data

        # tutor_name should be None if user has wrong role
        self.assertIsNone(data["tutor_name"])

    def test_parent_with_wrong_role_not_exposed(self):
        """Test that users with incorrect role are not exposed as parent"""
        uid7 = str(uuid4())[:8]
        wrong_role_user = User.objects.create_user(
            username=f"wrong_role_user2_{uid7}",
            email=f"wrong2_{uid7}@example.com",
            password="testpass123",
            role=User.Role.TUTOR,  # Tutor instead of Parent
            first_name="Wrong",
            last_name="Role",
            is_active=True,
        )
        self.student_profile.parent = wrong_role_user
        self.student_profile.save()

        serializer = StudentProfileSerializer(self.student_profile)
        data = serializer.data

        # parent_name should be None if user has wrong role
        self.assertIsNone(data["parent_name"])

    def test_multiple_inactive_tutors_all_hidden(self):
        """Test that all inactive tutors are hidden in serializer"""
        profiles = []
        for i in range(3):
            uid8 = str(uuid4())[:8]
            user = User.objects.create_user(
                username=f"student_multi_{i}_{uid8}",
                email=f"student_multi_{i}_{uid8}@example.com",
                password="testpass123",
                role=User.Role.STUDENT,
                first_name=f"Student{i}",
                last_name="Multi",
            )
            profile = StudentProfile.objects.create(
                user=user,
                grade=10,
                goal="Test",
                tutor=self.inactive_tutor,
            )
            profiles.append(profile)

        for profile in profiles:
            serializer = StudentProfileSerializer(profile)
            data = serializer.data
            self.assertIsNone(
                data["tutor_name"],
                f"Inactive tutor name exposed for profile {profile.id}",
            )

    def test_serializer_data_integrity(self):
        """Test that other fields are still returned correctly despite is_active check"""
        self.student_profile.tutor = self.active_tutor
        self.student_profile.parent = self.active_parent
        self.student_profile.grade = 11
        self.student_profile.save()

        serializer = StudentProfileSerializer(self.student_profile)
        data = serializer.data

        # Other fields should be present and correct
        self.assertEqual(data["grade"], 11)
        self.assertEqual(data["id"], self.student_profile.id)
        # Names should be exposed for active users
        self.assertIsNotNone(data["tutor_name"])
        self.assertIsNotNone(data["parent_name"])


class InformationDisclosureAPITestCase(APITestCase):
    """API-level tests for information disclosure"""

    def setUp(self):
        """Create test data for API tests"""
        uid_api = str(uuid4())[:8]
        self.student_user = User.objects.create_user(
            username=f"student_api_{uid_api}",
            email=f"student_api_{uid_api}@example.com",
            password="testpass123",
            role=User.Role.STUDENT,
            first_name="API",
            last_name="Student",
        )

        uid_tutor_api = str(uuid4())[:8]
        self.inactive_tutor = User.objects.create_user(
            username=f"tutor_inactive_api_{uid_tutor_api}",
            email=f"tutor_inactive_api_{uid_tutor_api}@example.com",
            password="testpass123",
            role=User.Role.TUTOR,
            first_name="Inactive",
            last_name="Tutor",
            is_active=False,
        )

        self.student_profile = StudentProfile.objects.create(
            user=self.student_user,
            grade=10,
            goal="API Test",
            tutor=self.inactive_tutor,
        )

    def test_api_endpoint_inactive_tutor_hidden(self):
        """Test API endpoint does not expose inactive tutor names"""
        self.client.force_authenticate(user=self.student_user)

        # This would normally be /api/student-profile/ or similar
        # Testing serializer behavior directly for now
        serializer = StudentProfileSerializer(self.student_profile, context={"request": None})
        data = serializer.data

        # Inactive tutor name should NOT be in response
        self.assertIsNone(data["tutor_name"])
