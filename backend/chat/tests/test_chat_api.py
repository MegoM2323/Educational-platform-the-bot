"""
API tests for Chat endpoints.

Tests HTTP endpoints for:
1. Chat creation via POST /api/chat/
2. Chat listing via GET /api/chat/
3. Chat details via GET /api/chat/{id}/
4. Message sending via POST /api/chat/{id}/send_message/
5. Message deletion via POST /api/chat/{id}/messages/{msg_id}/delete/
"""

import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework import status

from chat.models import ChatRoom, ChatParticipant, Message
from accounts.models import StudentProfile, ParentProfile, TutorProfile
from materials.models import Subject, SubjectEnrollment

User = get_user_model()


def get_auth_client(user):
    """Helper to create authenticated API client."""
    client = APIClient()
    refresh = RefreshToken.for_user(user)
    token = str(refresh.access_token)
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    return client


class TestChatAPICreation:
    """Test chat creation via API endpoints."""

    @pytest.fixture(autouse=True)
    def setup(self, db):
        """Setup test users."""
        self.student = User.objects.create_user(
            username="student",
            email="student@test.com",
            password="pass123",
            role="student",
            is_active=True,
        )
        StudentProfile.objects.create(user=self.student, grade=10)

        self.teacher = User.objects.create_user(
            username="teacher",
            email="teacher@test.com",
            password="pass123",
            role="teacher",
            is_active=True,
        )

        self.other_student = User.objects.create_user(
            username="other_student",
            email="other@test.com",
            password="pass123",
            role="student",
            is_active=True,
        )
        StudentProfile.objects.create(user=self.other_student, grade=10)

        # Create enrollment for student-teacher relationship
        subject = Subject.objects.create(name="Math", color="#FF0000")
        SubjectEnrollment.objects.create(
            student=self.student,
            teacher=self.teacher,
            subject=subject,
            status=SubjectEnrollment.Status.ACTIVE,
        )

    def test_student_can_create_chat_with_teacher_via_api(self):
        """POST /api/chat/ - Student creates chat with teacher."""
        client = get_auth_client(self.student)

        response = client.post(
            "/api/chat/",
            {"recipient_id": self.teacher.id},
            format="json",
        )

        assert response.status_code == status.HTTP_201_CREATED
        assert response.data["id"] is not None
        assert response.data["type"] == "direct"

    def test_student_cannot_create_chat_with_another_student_via_api(self):
        """POST /api/chat/ - Student blocked from creating chat with another student."""
        client = get_auth_client(self.student)

        response = client.post(
            "/api/chat/",
            {"recipient_id": self.other_student.id},
            format="json",
        )

        assert response.status_code == status.HTTP_403_FORBIDDEN

    def test_create_chat_without_recipient_id_returns_400(self):
        """POST /api/chat/ - Missing recipient_id returns 400."""
        client = get_auth_client(self.student)

        response = client.post("/api/chat/", {}, format="json")

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert "recipient_id" in response.data

    def test_create_chat_with_nonexistent_user_returns_400(self):
        """POST /api/chat/ - Nonexistent recipient returns 400."""
        client = get_auth_client(self.student)

        response = client.post(
            "/api/chat/",
            {"recipient_id": 99999},
            format="json",
        )

        assert response.status_code == status.HTTP_400_BAD_REQUEST
        assert "recipient_id" in response.data

    def test_create_chat_returns_existing_chat_if_already_exists(self):
        """POST /api/chat/ - Returns existing chat if already created."""
        client = get_auth_client(self.student)

        # Create first time
        response1 = client.post(
            "/api/chat/",
            {"recipient_id": self.teacher.id},
            format="json",
        )
        chat_id_1 = response1.data["id"]

        # Create again
        response2 = client.post(
            "/api/chat/",
            {"recipient_id": self.teacher.id},
            format="json",
        )
        chat_id_2 = response2.data["id"]

        # Should be same chat
        assert chat_id_1 == chat_id_2

    def test_unauthenticated_cannot_create_chat(self):
        """POST /api/chat/ - Unauthenticated request returns 401."""
        client = APIClient()

        response = client.post(
            "/api/chat/",
            {"recipient_id": self.teacher.id},
            format="json",
        )

        assert response.status_code == status.HTTP_401_UNAUTHORIZED


class TestChatAPIListing:
    """Test chat listing via GET /api/chat/."""

    @pytest.fixture(autouse=True)
    def setup(self, db):
        """Setup test users with chats."""
        self.student = User.objects.create_user(
            username="student",
            email="student@test.com",
            password="pass123",
            role="student",
            is_active=True,
        )
        StudentProfile.objects.create(user=self.student, grade=10)

        self.teacher1 = User.objects.create_user(
            username="teacher1",
            email="teacher1@test.com",
            password="pass123",
            role="teacher",
            is_active=True,
        )

        self.teacher2 = User.objects.create_user(
            username="teacher2",
            email="teacher2@test.com",
            password="pass123",
            role="teacher",
            is_active=True,
        )

        # Create enrollments
        subject1 = Subject.objects.create(name="Math", color="#FF0000")
        SubjectEnrollment.objects.create(
            student=self.student,
            teacher=self.teacher1,
            subject=subject1,
            status=SubjectEnrollment.Status.ACTIVE,
        )

        subject2 = Subject.objects.create(name="English", color="#00FF00")
        SubjectEnrollment.objects.create(
            student=self.student,
            teacher=self.teacher2,
            subject=subject2,
            status=SubjectEnrollment.Status.ACTIVE,
        )

        # Create chats
        self.chat1 = ChatRoom.objects.create(type="direct")
        ChatParticipant.objects.create(room=self.chat1, user=self.student)
        ChatParticipant.objects.create(room=self.chat1, user=self.teacher1)

        self.chat2 = ChatRoom.objects.create(type="direct")
        ChatParticipant.objects.create(room=self.chat2, user=self.student)
        ChatParticipant.objects.create(room=self.chat2, user=self.teacher2)

    def test_student_can_list_their_chats_via_api(self):
        """GET /api/chat/ - Student sees their chats."""
        client = get_auth_client(self.student)

        response = client.get("/api/chat/")

        assert response.status_code == status.HTTP_200_OK
        assert "results" in response.data or isinstance(response.data, list)

    def test_student_sees_correct_number_of_chats(self):
        """GET /api/chat/ - Returns correct count of chats."""
        client = get_auth_client(self.student)

        response = client.get("/api/chat/")

        data = response.data["results"] if "results" in response.data else response.data
        assert len(data) >= 2  # At least 2 chats created in setup
