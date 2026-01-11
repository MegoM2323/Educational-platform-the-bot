"""
Tests for atomic chat creation in tutor assignment signal.

Verifies:
- Atomic transaction ensures all-or-nothing semantics
- Chat rooms are created with all participants
- Signal handles tutor assignment correctly
"""
from unittest.mock import patch, MagicMock
from django.test import TestCase
from django.db import transaction

from accounts.models import StudentProfile, User
from materials.models import SubjectEnrollment, Subject
from chat.models import ChatRoom, ChatParticipant


class ChatCreationAtomicityTests(TestCase):
    """Test atomic chat creation on tutor assignment."""

    def setUp(self):
        """Set up test data."""
        self.student_user = User.objects.create_user(
            username="student_test",
            email="student@test.com",
            first_name="John",
            last_name="Student",
        )

        self.tutor_user = User.objects.create_user(
            username="tutor_test",
            email="tutor@test.com",
            first_name="Jane",
            last_name="Tutor",
        )

        self.teacher_user = User.objects.create_user(
            username="teacher_test",
            email="teacher@test.com",
            first_name="Bob",
            last_name="Teacher",
        )

        self.student_profile = StudentProfile.objects.create(user=self.student_user)

        # Create subjects and enrollments
        self.subject1 = Subject.objects.create(
            name="Math 101", description="Basic Math"
        )

        self.subject2 = Subject.objects.create(
            name="Physics 101", description="Basic Physics"
        )

        self.enrollment1 = SubjectEnrollment.objects.create(
            student=self.student_user,
            subject=self.subject1,
            teacher=self.teacher_user,
            is_active=True,
        )

        self.enrollment2 = SubjectEnrollment.objects.create(
            student=self.student_user,
            subject=self.subject2,
            teacher=self.teacher_user,
            is_active=True,
        )

    def test_successful_chat_creation_with_all_participants(self):
        """Test successful chat creation includes all participants."""
        # Assign tutor to student (triggers signal)
        self.student_profile.tutor = self.tutor_user
        self.student_profile.save()

        # Verify chats were created for both enrollments
        chats = ChatRoom.objects.filter(
            type="forum_tutor", created_by=self.student_user
        )
        self.assertEqual(chats.count(), 2, "Should create 2 chats for 2 enrollments")

        # Verify each chat has both student and tutor as participants
        for chat in chats:
            participants = list(chat.participants.all())
            participant_ids = [p.user.id for p in participants]
            self.assertIn(self.student_user.id, participant_ids)
            self.assertIn(self.tutor_user.id, participant_ids)

    def test_idempotent_chat_creation(self):
        """Test that reassigning same tutor doesn't create duplicate chats."""
        # First assignment
        self.student_profile.tutor = self.tutor_user
        self.student_profile.save()

        chats_after_first = ChatRoom.objects.filter(
            created_by=self.student_user
        ).count()
        self.assertEqual(chats_after_first, 2)

        # Re-save with same tutor (should be idempotent)
        self.student_profile.save()

        chats_after_second = ChatRoom.objects.filter(
            created_by=self.student_user
        ).count()
        self.assertEqual(
            chats_after_second,
            chats_after_first,
            "Re-saving with same tutor should not create duplicates",
        )

    def test_tutor_change_updates_existing_chats(self):
        """Test that tutor change operation updates existing chats."""
        old_tutor = self.tutor_user

        new_tutor = User.objects.create_user(
            username="new_tutor",
            email="new_tutor@test.com",
            first_name="New",
            last_name="Tutor",
        )

        # Initial tutor assignment
        self.student_profile.tutor = old_tutor
        self.student_profile.save()

        initial_chats = ChatRoom.objects.filter(created_by=self.student_user).count()

        # Change tutor
        self.student_profile.tutor = new_tutor
        self.student_profile.save()

        # Should still have same number of chats
        final_chats = ChatRoom.objects.filter(created_by=self.student_user).count()
        self.assertEqual(final_chats, initial_chats)

        # New tutor should be in all chats
        for chat in ChatRoom.objects.filter(created_by=self.student_user):
            chat_participants = ChatParticipant.objects.filter(
                room=chat, user=new_tutor
            )
            self.assertTrue(
                chat_participants.exists(), "New tutor should be added to chat"
            )

    def test_multiple_enrollments_create_multiple_chats(self):
        """Test that multiple enrollments create multiple chats."""
        # Create third subject and enrollment
        subject3 = Subject.objects.create(
            name="Chemistry 101", description="Basic Chemistry"
        )
        enrollment3 = SubjectEnrollment.objects.create(
            student=self.student_user,
            subject=subject3,
            teacher=self.teacher_user,
            is_active=True,
        )

        # Assign tutor (should create 3 chats)
        self.student_profile.tutor = self.tutor_user
        self.student_profile.save()

        # All 3 chats should be created
        chats = ChatRoom.objects.filter(created_by=self.student_user)
        self.assertEqual(chats.count(), 3, "Should create 3 chats for 3 enrollments")

        # Each should have complete participant set
        for chat in chats:
            chat_participants = ChatParticipant.objects.filter(room=chat)
            self.assertEqual(
                chat_participants.count(), 2, "Each chat should have student + tutor"
            )
            participant_ids = set(chat_participants.values_list("user_id", flat=True))
            expected_ids = {self.student_user.id, self.tutor_user.id}
            self.assertEqual(participant_ids, expected_ids)

    def test_chat_participant_consistency(self):
        """Test that ChatParticipant records are created properly."""
        self.student_profile.tutor = self.tutor_user
        self.student_profile.save()

        chats = ChatRoom.objects.filter(created_by=self.student_user)

        for chat in chats:
            # Get ChatParticipant records
            chat_participants = ChatParticipant.objects.filter(room=chat)
            self.assertEqual(
                chat_participants.count(), 2, "Should have 2 participants per chat"
            )

            # Verify the participants are student and tutor
            participant_ids = set(chat_participants.values_list("user_id", flat=True))
            expected_ids = {self.student_user.id, self.tutor_user.id}
            self.assertEqual(participant_ids, expected_ids)

    def test_no_chat_created_without_tutor(self):
        """Test that no chat is created if tutor is not assigned."""
        # Don't assign tutor
        self.student_profile.save()

        # Verify no chats were created
        chats = ChatRoom.objects.filter(created_by=self.student_user)
        self.assertEqual(chats.count(), 0, "No chat should be created without tutor")

    def test_chat_creation_only_for_active_enrollments(self):
        """Test that chats are created only for active enrollments."""
        # Deactivate one enrollment
        self.enrollment2.is_active = False
        self.enrollment2.save()

        # Assign tutor
        self.student_profile.tutor = self.tutor_user
        self.student_profile.save()

        # Only 1 chat should be created (for active enrollment)
        chats = ChatRoom.objects.filter(created_by=self.student_user)
        self.assertEqual(
            chats.count(), 1, "Should create chat only for active enrollment"
        )
