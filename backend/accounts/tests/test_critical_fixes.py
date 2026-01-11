"""
Critical fixes tests for avatar upload, export, permissions, and bulk operations.

Tests cover:
1. Avatar Upload Tests (profile_views.py)
2. Parent Profile Export Tests (export.py)
3. Permission Tests (permissions.py)
4. Bulk Operations Permission Tests (bulk_views.py)
"""

import json
from io import BytesIO
from PIL import Image
from django.test import TestCase, RequestFactory
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APITestCase, APIClient, force_authenticate
from rest_framework.authtoken.models import Token
from rest_framework import status

from accounts.models import User, StudentProfile, TeacherProfile, TutorProfile, ParentProfile
from accounts.permissions import IsAdminUser, IsStaffOrAdmin
from accounts.profile_views import (
    StudentProfileView,
    TeacherProfileView,
    TutorProfileView,
    ParentProfileView,
)
from accounts.export import UserDataExporter
from accounts.bulk_views import BulkUserOperationsViewSet


def create_valid_image_file(filename="test.jpg"):
    """Helper to create a valid test image file."""
    img = Image.new('RGB', (100, 100), color='red')
    img_io = BytesIO()
    img.save(img_io, format='JPEG')
    img_io.seek(0)
    return SimpleUploadedFile(filename, img_io.getvalue(), content_type="image/jpeg")


class AvatarUploadTestCase(APITestCase):
    """Test avatar upload functionality for all profile types."""

    def setUp(self):
        """Create test users for all roles."""
        import uuid
        self.client = APIClient()
        suffix = str(uuid.uuid4())[:8]

        # Create student
        self.student = User.objects.create_user(
            username=f"student_{suffix}",
            email=f"student_{suffix}@test.com",
            password="pass123",
            role="student"
        )
        self.student.is_active = True
        self.student.save()

        # Create teacher
        self.teacher = User.objects.create_user(
            username=f"teacher_{suffix}",
            email=f"teacher_{suffix}@test.com",
            password="pass123",
            role="teacher"
        )
        self.teacher.is_active = True
        self.teacher.save()

        # Create tutor
        self.tutor = User.objects.create_user(
            username=f"tutor_{suffix}",
            email=f"tutor_{suffix}@test.com",
            password="pass123",
            role="tutor"
        )
        self.tutor.is_active = True
        self.tutor.save()

        # Create parent
        self.parent = User.objects.create_user(
            username=f"parent_{suffix}",
            email=f"parent_{suffix}@test.com",
            password="pass123",
            role="parent"
        )
        self.parent.is_active = True
        self.parent.save()


    def test_student_avatar_upload_authenticated(self):
        """Test student can upload avatar when authenticated."""
        token = Token.objects.create(user=self.student)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")

        avatar_file = create_valid_image_file()
        response = self.client.patch(
            "/api/profile/student/",
            {"avatar": avatar_file},
            format="multipart"
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.student.refresh_from_db()
        self.assertIsNotNone(self.student.avatar)

    def test_student_avatar_upload_unauthenticated(self):
        """Test student avatar upload fails without authentication."""
        avatar_file = create_valid_image_file()
        response = self.client.patch(
            "/api/profile/student/",
            {"avatar": avatar_file},
            format="multipart"
        )

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_teacher_avatar_upload_authenticated(self):
        """Test teacher can upload avatar when authenticated."""
        token = Token.objects.create(user=self.teacher)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")

        avatar_file = create_valid_image_file()
        response = self.client.patch(
            "/api/profile/teacher/",
            {"avatar": avatar_file},
            format="multipart"
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.teacher.refresh_from_db()
        self.assertIsNotNone(self.teacher.avatar)

    def test_teacher_avatar_upload_unauthenticated(self):
        """Test teacher avatar upload fails without authentication."""
        avatar_file = create_valid_image_file()
        response = self.client.patch(
            "/api/profile/teacher/",
            {"avatar": avatar_file},
            format="multipart"
        )

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_tutor_avatar_upload_authenticated(self):
        """Test tutor can upload avatar when authenticated."""
        token = Token.objects.create(user=self.tutor)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")

        avatar_file = create_valid_image_file()
        response = self.client.patch(
            "/api/profile/tutor/",
            {"avatar": avatar_file},
            format="multipart"
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.tutor.refresh_from_db()
        self.assertIsNotNone(self.tutor.avatar)

    def test_tutor_avatar_upload_unauthenticated(self):
        """Test tutor avatar upload fails without authentication."""
        avatar_file = create_valid_image_file()
        response = self.client.patch(
            "/api/profile/tutor/",
            {"avatar": avatar_file},
            format="multipart"
        )

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_parent_avatar_upload_authenticated(self):
        """Test parent can upload avatar when authenticated."""
        token = Token.objects.create(user=self.parent)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")

        avatar_file = create_valid_image_file()
        response = self.client.patch(
            "/api/profile/parent/",
            {"avatar": avatar_file},
            format="multipart"
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.parent.refresh_from_db()
        self.assertIsNotNone(self.parent.avatar)

    def test_parent_avatar_upload_unauthenticated(self):
        """Test parent avatar upload fails without authentication."""
        avatar_file = create_valid_image_file()
        response = self.client.patch(
            "/api/profile/parent/",
            {"avatar": avatar_file},
            format="multipart"
        )

        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_avatar_upload_uses_request_user(self):
        """Test that avatar upload uses request.user correctly (not another user)."""
        token = Token.objects.create(user=self.student)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")

        avatar_file = create_valid_image_file()
        response = self.client.patch(
            "/api/profile/student/",
            {"avatar": avatar_file},
            format="multipart"
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        # Verify the avatar belongs to the authenticated user (student), not another user
        self.student.refresh_from_db()
        self.teacher.refresh_from_db()

        self.assertIsNotNone(self.student.avatar)
        self.assertIsNone(self.teacher.avatar)  # Teacher should not have avatar

    def test_avatar_upload_missing_file(self):
        """Test avatar upload with missing/invalid file."""
        token = Token.objects.create(user=self.student)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")

        # Try to upload without file
        response = self.client.patch(
            "/api/profile/student/",
            {"first_name": "John"},
            format="json"
        )

        # Should succeed (no avatar to upload)
        self.assertEqual(response.status_code, status.HTTP_200_OK)


class ParentProfileExportTestCase(TestCase):
    """Test parent profile export functionality."""

    def setUp(self):
        """Create test parent user with children."""
        self.parent = User.objects.create_user(
            username="parent",
            email="parent@test.com",
            password="pass123",
            role="parent"
        )
        self.parent_profile = ParentProfile.objects.create(user=self.parent)

        # Create child students
        self.child1 = User.objects.create_user(
            username="child1",
            email="child1@test.com",
            password="pass123",
            role="student"
        )
        StudentProfile.objects.create(user=self.child1, parent=self.parent)

        self.child2 = User.objects.create_user(
            username="child2",
            email="child2@test.com",
            password="pass123",
            role="student"
        )
        StudentProfile.objects.create(user=self.child2, parent=self.parent)

    def test_parent_profile_export_present(self):
        """Test export with ParentProfile present."""
        exporter = UserDataExporter(self.parent)
        data = exporter.collect_all_data()

        self.assertIn("profile", data)
        self.assertIn("parent", data["profile"])
        parent_profile = data["profile"]["parent"]
        self.assertIsNotNone(parent_profile)

    def test_parent_profile_missing_none_check(self):
        """Test export with ParentProfile missing (None check)."""
        # Delete parent profile
        self.parent_profile.delete()

        exporter = UserDataExporter(self.parent)
        data = exporter.collect_all_data()

        # Should not crash, should handle missing profile gracefully
        self.assertIn("profile", data)

    def test_parent_children_count_calculation(self):
        """Test children count calculation in export."""
        exporter = UserDataExporter(self.parent)
        data = exporter.collect_all_data()

        parent_profile = data["profile"].get("parent", {})
        self.assertEqual(parent_profile.get("children_count"), 2)

    def test_parent_telegram_field_export(self):
        """Test telegram field is exported for parent."""
        self.parent_profile.telegram = "parent_tg_username"
        self.parent_profile.save()

        exporter = UserDataExporter(self.parent)
        data = exporter.collect_all_data()

        parent_profile = data["profile"]["parent"]
        self.assertEqual(parent_profile.get("telegram"), "parent_tg_username")

    def test_parent_export_no_children(self):
        """Test export with parent but no children."""
        # Create new parent without children
        parent2 = User.objects.create_user(
            username="parent2",
            email="parent2@test.com",
            password="pass123",
            role="parent"
        )
        ParentProfile.objects.create(user=parent2)

        exporter = UserDataExporter(parent2)
        data = exporter.collect_all_data()

        parent_profile = data["profile"].get("parent", {})
        self.assertEqual(parent_profile.get("children_count"), 0)

    def test_parent_export_multiple_children(self):
        """Test export with parent and multiple children."""
        # Add more children
        for i in range(3, 6):
            child = User.objects.create_user(
                username=f"child{i}",
                email=f"child{i}@test.com",
                password="pass123",
                role="student"
            )
            StudentProfile.objects.create(user=child, parent=self.parent)

        exporter = UserDataExporter(self.parent)
        data = exporter.collect_all_data()

        parent_profile = data["profile"]["parent"]
        self.assertEqual(parent_profile.get("children_count"), 5)


class PermissionTestCase(TestCase):
    """Test permission classes."""

    def setUp(self):
        """Create test users."""
        import uuid
        self.factory = RequestFactory()
        suffix = str(uuid.uuid4())[:8]

        self.admin_user = User.objects.create_user(
            username=f"admin_{suffix}",
            email=f"admin_{suffix}@test.com",
            password="pass123",
            role="admin"
        )
        self.admin_user.is_staff = True
        self.admin_user.is_superuser = True
        self.admin_user.is_active = True
        self.admin_user.save()

        self.staff_user = User.objects.create_user(
            username=f"staff_{suffix}",
            email=f"staff_{suffix}@test.com",
            password="pass123",
            role="teacher"
        )
        self.staff_user.is_staff = True
        self.staff_user.is_active = True
        self.staff_user.save()

        self.regular_user = User.objects.create_user(
            username=f"regular_{suffix}",
            email=f"regular_{suffix}@test.com",
            password="pass123",
            role="student"
        )
        self.regular_user.is_active = True
        self.regular_user.save()

        self.inactive_user = User.objects.create_user(
            username=f"inactive_{suffix}",
            email=f"inactive_{suffix}@test.com",
            password="pass123",
            role="student"
        )
        self.inactive_user.is_active = False
        self.inactive_user.save()

    def test_is_admin_user_with_staff_user(self):
        """Test IsAdminUser permission with staff user."""
        request = self.factory.get("/")
        request.user = self.staff_user

        permission = IsAdminUser()
        self.assertTrue(permission.has_permission(request, None))

    def test_is_admin_user_with_superuser(self):
        """Test IsAdminUser permission with superuser."""
        request = self.factory.get("/")
        request.user = self.admin_user

        permission = IsAdminUser()
        self.assertTrue(permission.has_permission(request, None))

    def test_is_admin_user_with_regular_user(self):
        """Test IsAdminUser permission denies regular user."""
        request = self.factory.get("/")
        request.user = self.regular_user

        permission = IsAdminUser()
        self.assertFalse(permission.has_permission(request, None))

    def test_is_admin_user_with_anonymous_user(self):
        """Test IsAdminUser permission denies anonymous user."""
        request = self.factory.get("/")
        from django.contrib.auth.models import AnonymousUser
        request.user = AnonymousUser()

        permission = IsAdminUser()
        self.assertFalse(permission.has_permission(request, None))

    def test_is_admin_user_with_inactive_user(self):
        """Test IsAdminUser permission denies inactive user."""
        request = self.factory.get("/")
        request.user = self.inactive_user

        permission = IsAdminUser()
        self.assertFalse(permission.has_permission(request, None))

    def test_is_staff_or_admin_with_staff(self):
        """Test IsStaffOrAdmin permission with staff user."""
        request = self.factory.get("/")
        request.user = self.staff_user

        permission = IsStaffOrAdmin()
        self.assertTrue(permission.has_permission(request, None))

    def test_is_staff_or_admin_with_superuser(self):
        """Test IsStaffOrAdmin permission with superuser."""
        request = self.factory.get("/")
        request.user = self.admin_user

        permission = IsStaffOrAdmin()
        self.assertTrue(permission.has_permission(request, None))

    def test_is_staff_or_admin_denies_regular(self):
        """Test IsStaffOrAdmin permission denies regular user."""
        request = self.factory.get("/")
        request.user = self.regular_user

        permission = IsStaffOrAdmin()
        self.assertFalse(permission.has_permission(request, None))


class BulkOperationsPermissionTestCase(APITestCase):
    """Test bulk operations permission integration."""

    def setUp(self):
        """Create test users."""
        import uuid
        self.client = APIClient()
        suffix = str(uuid.uuid4())[:8]

        self.admin = User.objects.create_user(
            username=f"admin_{suffix}",
            email=f"admin_{suffix}@test.com",
            password="pass123",
            role="admin"
        )
        self.admin.is_staff = True
        self.admin.is_superuser = True
        self.admin.is_active = True
        self.admin.save()

        self.staff = User.objects.create_user(
            username=f"staff_{suffix}",
            email=f"staff_{suffix}@test.com",
            password="pass123",
            role="teacher"
        )
        self.staff.is_staff = True
        self.staff.is_active = True
        self.staff.save()

        self.regular = User.objects.create_user(
            username=f"regular_{suffix}",
            email=f"regular_{suffix}@test.com",
            password="pass123",
            role="student"
        )
        self.regular.is_active = True
        self.regular.save()

        self.target_user = User.objects.create_user(
            username=f"target_{suffix}",
            email=f"target_{suffix}@test.com",
            password="pass123",
            role="student"
        )
        self.target_user.is_active = True
        self.target_user.save()

    def test_bulk_operations_with_admin_user(self):
        """Test bulk operations with admin user."""
        token = Token.objects.create(user=self.admin)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")

        response = self.client.post(
            "/api/admin/users/bulk-activate/",
            {"user_ids": [self.target_user.id]},
            format="json"
        )

        # Should succeed (200 or 201)
        self.assertIn(response.status_code, [status.HTTP_200_OK, status.HTTP_201_CREATED])

    def test_bulk_operations_with_staff_user(self):
        """Test bulk operations with staff user."""
        token = Token.objects.create(user=self.staff)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")

        response = self.client.post(
            "/api/admin/users/bulk-activate/",
            {"user_ids": [self.target_user.id]},
            format="json"
        )

        # Should succeed (200 or 201)
        self.assertIn(response.status_code, [status.HTTP_200_OK, status.HTTP_201_CREATED])

    def test_bulk_operations_denies_non_admin_user(self):
        """Test bulk operations denies non-admin user."""
        token = Token.objects.create(user=self.regular)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")

        response = self.client.post(
            "/api/admin/users/bulk-activate/",
            {"user_ids": [self.target_user.id]},
            format="json"
        )

        # Should be forbidden (403)
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_bulk_operations_denies_unauthenticated(self):
        """Test bulk operations denies unauthenticated user."""
        response = self.client.post(
            "/api/admin/users/bulk-activate/",
            {"user_ids": [self.target_user.id]},
            format="json"
        )

        # Should be unauthorized (401)
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_bulk_operations_permission_classes_integration(self):
        """Test that permission_classes are properly integrated."""
        # Verify that BulkUserOperationsViewSet has correct permissions
        from accounts.bulk_views import BulkUserOperationsViewSet

        viewset = BulkUserOperationsViewSet()
        self.assertIn(IsAdminUser, viewset.permission_classes)


class AvatarUploadRequestUserTestCase(APITestCase):
    """Test that avatar upload uses request.user correctly."""

    def setUp(self):
        """Create test users."""
        import uuid
        self.client = APIClient()
        suffix = str(uuid.uuid4())[:8]

        self.user1 = User.objects.create_user(
            username=f"user1_{suffix}",
            email=f"user1_{suffix}@test.com",
            password="pass123",
            role="student"
        )
        self.user1.is_active = True
        self.user1.save()

        self.user2 = User.objects.create_user(
            username=f"user2_{suffix}",
            email=f"user2_{suffix}@test.com",
            password="pass123",
            role="student"
        )
        self.user2.is_active = True
        self.user2.save()

    def test_avatar_upload_uses_authenticated_user(self):
        """Test that avatar upload is bound to authenticated request.user."""
        token1 = Token.objects.create(user=self.user1)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token1.key}")

        avatar_file = create_valid_image_file()
        response = self.client.patch(
            "/api/profile/student/",
            {"avatar": avatar_file},
            format="multipart"
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        # Verify avatar belongs to user1, not user2
        self.user1.refresh_from_db()
        self.user2.refresh_from_db()

        self.assertIsNotNone(self.user1.avatar)
        self.assertIsNone(self.user2.avatar)

    def test_avatar_upload_does_not_affect_other_users(self):
        """Test that uploading avatar for one user doesn't affect others."""
        token1 = Token.objects.create(user=self.user1)
        token2 = Token.objects.create(user=self.user2)

        # User1 uploads avatar
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token1.key}")
        avatar_file = create_valid_image_file("test1.jpg")
        response = self.client.patch(
            "/api/profile/student/",
            {"avatar": avatar_file},
            format="multipart"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        # User2 uploads avatar
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token2.key}")
        avatar_file = create_valid_image_file("test2.jpg")
        response = self.client.patch(
            "/api/profile/student/",
            {"avatar": avatar_file},
            format="multipart"
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK)

        # Verify both have avatars but different ones
        self.user1.refresh_from_db()
        self.user2.refresh_from_db()

        self.assertIsNotNone(self.user1.avatar)
        self.assertIsNotNone(self.user2.avatar)
        self.assertNotEqual(
            self.user1.avatar.url if self.user1.avatar else None,
            self.user2.avatar.url if self.user2.avatar else None
        )
