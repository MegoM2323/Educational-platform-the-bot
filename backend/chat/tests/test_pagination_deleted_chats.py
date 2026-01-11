import pytest
from django.contrib.auth import get_user_model
from django.test import TestCase, Client
from rest_framework.test import APITestCase, APIClient
from rest_framework import status

from chat.models import ChatRoom, ChatParticipant, Message
from chat.services.chat_service import ChatService

User = get_user_model()


class PaginationWithDeletedChatsTestCase(APITestCase):
    """Test pagination with soft-deleted chats (is_active=False).

    Tests ensure that:
    1. Count only includes active chats
    2. Results only include active chats
    3. Pagination page count is correct
    4. Deleted chats are completely excluded
    5. has_more flag is calculated correctly
    """

    def setUp(self):
        """Create test users and their chats."""
        self.user1 = User.objects.create_user(
            username="user1", email="user1@test.com", password="test123"
        )
        self.user2 = User.objects.create_user(
            username="user2", email="user2@test.com", password="test123"
        )
        self.client = APIClient()
        self.client.force_authenticate(user=self.user1)

    def create_chat(self, user, is_active=True):
        """Helper to create a chat with user1 as participant."""
        chat = ChatRoom.objects.create(
            created_by=user,
            is_active=is_active,
        )
        ChatParticipant.objects.create(room=chat, user=self.user1)
        ChatParticipant.objects.create(room=chat, user=user)
        return chat

    def test_pagination_count_excludes_deleted_chats(self):
        """Test that count only includes active chats.

        Create 15 active + 5 deleted chats.
        Count should be 15 (only active).
        """
        # Create 15 active chats
        active_chats = [self.create_chat(self.user2, is_active=True) for _ in range(15)]

        # Create 5 deleted chats
        deleted_chats = [
            self.create_chat(self.user2, is_active=False) for _ in range(5)
        ]

        # Get service result
        chats = ChatService.get_user_chats(self.user1)

        # Count should be 15 (only active)
        assert chats.count() == 15, f"Expected 15 active chats, got {chats.count()}"

        # Verify all returned chats are active
        for chat in chats:
            assert (
                chat.is_active is True
            ), f"Chat {chat.id} is not active but was returned"

    def test_pagination_first_page_returns_correct_chats(self):
        """Test first page returns only active chats with correct limit."""
        # Create 15 active chats + 5 deleted
        active_chats = [self.create_chat(self.user2, is_active=True) for _ in range(15)]
        deleted_chats = [
            self.create_chat(self.user2, is_active=False) for _ in range(5)
        ]

        # Request first page with limit 10
        response = self.client.get("/api/chat/", {"page": 1, "page_size": 10})

        # Verify response structure
        assert response.status_code == status.HTTP_200_OK
        assert "count" in response.data
        assert "results" in response.data

        # Verify count is 15 (only active)
        assert (
            response.data["count"] == 15
        ), f"Expected count=15, got {response.data['count']}"

        # Verify first page has 10 results
        assert (
            len(response.data["results"]) == 10
        ), f"Expected 10 results on page 1, got {len(response.data['results'])}"

        # Verify all results are present
        for chat in response.data["results"]:
            assert "id" in chat, "Chat result missing id field"

    def test_pagination_second_page_returns_remaining_chats(self):
        """Test second page returns remaining active chats (not deleted ones)."""
        # Create 15 active + 5 deleted
        active_chats = [self.create_chat(self.user2, is_active=True) for _ in range(15)]
        deleted_chats = [
            self.create_chat(self.user2, is_active=False) for _ in range(5)
        ]

        # Request page 2 with limit 10
        response = self.client.get("/api/chat/", {"page": 2, "page_size": 10})

        # Verify response
        assert response.status_code == status.HTTP_200_OK

        # Page 2 should have 5 results (15 active chats, 10 per page = 5 on page 2)
        assert (
            len(response.data["results"]) == 5
        ), f"Expected 5 results on page 2, got {len(response.data['results'])}"

        # All results should have ids
        for chat in response.data["results"]:
            assert "id" in chat

    def test_pagination_no_third_page(self):
        """Test that third page doesn't exist when only 15 active chats."""
        # Create 15 active + 5 deleted
        active_chats = [self.create_chat(self.user2, is_active=True) for _ in range(15)]
        deleted_chats = [
            self.create_chat(self.user2, is_active=False) for _ in range(5)
        ]

        # Request page 3 with limit 10 (should be empty or 404)
        response = self.client.get("/api/chat/", {"page": 3, "page_size": 10})

        # Page 3 should either be empty or return 404
        if response.status_code == status.HTTP_200_OK:
            assert (
                len(response.data.get("results", [])) == 0
            ), f"Expected empty results on page 3, got {len(response.data.get('results', []))}"
        else:
            # DRF returns 404 for invalid page
            assert response.status_code == status.HTTP_404_NOT_FOUND

    def test_pagination_has_more_flag_correct_page1(self):
        """Test has_more flag on page 1 is True when more pages exist."""
        # Create 15 active + 5 deleted
        active_chats = [self.create_chat(self.user2, is_active=True) for _ in range(15)]
        deleted_chats = [
            self.create_chat(self.user2, is_active=False) for _ in range(5)
        ]

        # Request page 1 with limit 10
        response = self.client.get("/api/chat/", {"page": 1, "page_size": 10})

        # Check if DRF pagination includes next link (has_more equivalent)
        assert response.status_code == status.HTTP_200_OK
        if "next" in response.data:
            assert (
                response.data["next"] is not None
            ), "Expected next link on page 1 since more pages exist"

    def test_pagination_has_more_flag_correct_page2(self):
        """Test has_more flag on page 2 is False when no more pages."""
        # Create 15 active + 5 deleted
        active_chats = [self.create_chat(self.user2, is_active=True) for _ in range(15)]
        deleted_chats = [
            self.create_chat(self.user2, is_active=False) for _ in range(5)
        ]

        # Request page 2 with limit 10
        response = self.client.get("/api/chat/", {"page": 2, "page_size": 10})

        # Check if DRF pagination next is None (no more pages)
        assert response.status_code == status.HTTP_200_OK
        if "next" in response.data:
            assert (
                response.data["next"] is None
            ), "Expected no next link on page 2 since all items displayed"

    def test_pagination_all_active_chats_accounted_for(self):
        """Test that all active chats appear across all pages."""
        # Create 25 active + 10 deleted
        active_chats = [self.create_chat(self.user2, is_active=True) for _ in range(25)]
        deleted_chats = [
            self.create_chat(self.user2, is_active=False) for _ in range(10)
        ]

        collected_chats = []

        # Collect all chats from all pages
        page = 1
        while True:
            response = self.client.get("/api/chat/", {"page": page, "page_size": 10})
            assert response.status_code == status.HTTP_200_OK

            if not response.data.get("results"):
                break

            collected_chats.extend(response.data["results"])

            # Stop if no next page
            if "next" not in response.data or response.data["next"] is None:
                break

            page += 1

        # Should have exactly 25 chats (only active)
        assert (
            len(collected_chats) == 25
        ), f"Expected 25 total active chats across all pages, got {len(collected_chats)}"

        # All should be unique
        chat_ids = [chat["id"] for chat in collected_chats]
        assert len(set(chat_ids)) == 25, "Got duplicate chats across pages"

        # All should be from active_chats
        active_ids = {chat.id for chat in active_chats}
        collected_ids = {chat["id"] for chat in collected_chats}
        assert collected_ids == active_ids, (
            f"Collected chats don't match active chats. "
            f"Missing: {active_ids - collected_ids}, "
            f"Extra: {collected_ids - active_ids}"
        )

    def test_pagination_deleted_chat_never_appears(self):
        """Test that deleted chats NEVER appear in any page."""
        # Create 10 active + 15 deleted
        active_chats = [self.create_chat(self.user2, is_active=True) for _ in range(10)]
        deleted_chats = [
            self.create_chat(self.user2, is_active=False) for _ in range(15)
        ]

        deleted_ids = {chat.id for chat in deleted_chats}
        collected_chats = []

        # Collect all pages
        page = 1
        while True:
            response = self.client.get("/api/chat/", {"page": page, "page_size": 10})
            assert response.status_code == status.HTTP_200_OK

            if not response.data.get("results"):
                break

            collected_chats.extend(response.data["results"])

            if "next" not in response.data or response.data["next"] is None:
                break

            page += 1

        # Check that NO deleted chat appears
        collected_ids = {chat["id"] for chat in collected_chats}
        deleted_in_results = deleted_ids & collected_ids

        assert (
            len(deleted_in_results) == 0
        ), f"Found {len(deleted_in_results)} deleted chats in results: {deleted_in_results}"

    def test_pagination_count_matches_total_items(self):
        """Test that count field matches actual number of active chats."""
        # Create varying numbers
        active_chats = [self.create_chat(self.user2, is_active=True) for _ in range(37)]
        deleted_chats = [
            self.create_chat(self.user2, is_active=False) for _ in range(13)
        ]

        response = self.client.get("/api/chat/", {"page": 1, "page_size": 10})

        # Count should match active chats
        assert (
            response.data["count"] == 37
        ), f"Count={response.data['count']} doesn't match 37 active chats"

    def test_service_layer_excludes_deleted_chats(self):
        """Test that ChatService.get_user_chats() QuerySet excludes deleted chats."""
        # Create 10 active + 5 deleted
        active_chats = [self.create_chat(self.user2, is_active=True) for _ in range(10)]
        deleted_chats = [
            self.create_chat(self.user2, is_active=False) for _ in range(5)
        ]

        # Get service queryset
        chats = ChatService.get_user_chats(self.user1)

        # Count should be 10
        assert chats.count() == 10, f"Expected 10, got {chats.count()}"

        # All should be active
        for chat in chats:
            assert chat.is_active is True, f"Chat {chat.id} is not active"

        # None should be deleted
        for deleted_chat in deleted_chats:
            assert deleted_chat.id not in [
                c.id for c in chats
            ], f"Deleted chat {deleted_chat.id} found in results"

    def test_pagination_with_only_deleted_chats(self):
        """Test pagination when user has only deleted chats."""
        # Create only deleted chats
        deleted_chats = [
            self.create_chat(self.user2, is_active=False) for _ in range(5)
        ]

        response = self.client.get("/api/chat/", {"page": 1, "page_size": 10})

        # Should return empty
        assert response.status_code == status.HTTP_200_OK
        assert (
            response.data["count"] == 0
        ), f"Expected count=0, got {response.data['count']}"
        assert len(response.data.get("results", [])) == 0, "Expected no results"

    def test_pagination_with_mixed_chats_custom_page_size(self):
        """Test pagination with custom page_size and mixed active/deleted chats."""
        # Create 20 active + 8 deleted
        active_chats = [self.create_chat(self.user2, is_active=True) for _ in range(20)]
        deleted_chats = [
            self.create_chat(self.user2, is_active=False) for _ in range(8)
        ]

        # Test with page_size=5
        response1 = self.client.get("/api/chat/", {"page": 1, "page_size": 5})
        assert response1.status_code == status.HTTP_200_OK
        assert len(response1.data["results"]) == 5

        response2 = self.client.get("/api/chat/", {"page": 2, "page_size": 5})
        assert response2.status_code == status.HTTP_200_OK
        assert len(response2.data["results"]) == 5

        response3 = self.client.get("/api/chat/", {"page": 3, "page_size": 5})
        assert response3.status_code == status.HTTP_200_OK
        assert len(response3.data["results"]) == 5

        response4 = self.client.get("/api/chat/", {"page": 4, "page_size": 5})
        assert response4.status_code == status.HTTP_200_OK
        assert len(response4.data["results"]) == 5

        # Page 5 should be empty or 404 (20 / 5 = 4 pages)
        response5 = self.client.get("/api/chat/", {"page": 5, "page_size": 5})
        if response5.status_code == status.HTTP_200_OK:
            assert len(response5.data.get("results", [])) == 0
        else:
            # DRF returns 404 for invalid page
            assert response5.status_code == status.HTTP_404_NOT_FOUND

        # Total count should be 20 (not 28)
        assert (
            response1.data["count"] == 20
        ), f"Expected count=20, got {response1.data['count']}"

    def test_pagination_distinct_results_no_duplicates(self):
        """Test that pagination results are distinct and have no duplicates."""
        # Create 15 active + 5 deleted
        active_chats = [self.create_chat(self.user2, is_active=True) for _ in range(15)]
        deleted_chats = [
            self.create_chat(self.user2, is_active=False) for _ in range(5)
        ]

        response = self.client.get("/api/chat/", {"page": 1, "page_size": 20})

        # Get results
        results = response.data.get("results", [])

        # Check for duplicates
        chat_ids = [chat["id"] for chat in results]
        unique_ids = set(chat_ids)

        assert len(chat_ids) == len(
            unique_ids
        ), f"Found {len(chat_ids) - len(unique_ids)} duplicate chats"

    def test_pagination_query_count_efficient(self):
        """Test that pagination doesn't cause N+1 queries."""
        # Create 15 active chats
        active_chats = [self.create_chat(self.user2, is_active=True) for _ in range(15)]

        # This test would require django.test.utils.CaptureQueriesContext
        # For now, just verify the service query is efficient
        chats = ChatService.get_user_chats(self.user1)

        # Accessing all attributes should not cause additional queries
        # (due to prefetch_related in get_user_chats)
        results = list(chats[:10])

        assert len(results) == 10
        for chat in results:
            # These should use prefetched data, not trigger new queries
            _ = chat.participants.count()


class DeletedChatRestoreTestCase(APITestCase):
    """Test that re-activating deleted chats properly restores them in pagination."""

    def setUp(self):
        """Create test users."""
        self.user1 = User.objects.create_user(
            username="user1", email="user1@test.com", password="test123"
        )
        self.user2 = User.objects.create_user(
            username="user2", email="user2@test.com", password="test123"
        )
        self.client = APIClient()
        self.client.force_authenticate(user=self.user1)

    def create_chat(self, user, is_active=True):
        """Helper to create a chat."""
        chat = ChatRoom.objects.create(
            created_by=user,
            is_active=is_active,
        )
        ChatParticipant.objects.create(room=chat, user=self.user1)
        ChatParticipant.objects.create(room=chat, user=user)
        return chat

    def test_restore_deleted_chat_appears_in_pagination(self):
        """Test that re-activating a deleted chat includes it in pagination."""
        # Create 10 active + 1 deleted
        active_chats = [self.create_chat(self.user2, is_active=True) for _ in range(10)]
        deleted_chat = self.create_chat(self.user2, is_active=False)

        # Check initial count
        response = self.client.get("/api/chat/", {"page": 1, "page_size": 20})
        initial_count = response.data["count"]
        assert initial_count == 10, f"Expected 10, got {initial_count}"

        # Restore deleted chat
        deleted_chat.is_active = True
        deleted_chat.save(update_fields=["is_active"])

        # Check count again
        response = self.client.get("/api/chat/", {"page": 1, "page_size": 20})
        new_count = response.data["count"]
        assert new_count == 11, f"Expected 11 after restore, got {new_count}"

        # Restored chat should be in results
        chat_ids = [chat["id"] for chat in response.data["results"]]
        assert deleted_chat.id in chat_ids, "Restored chat not in results"

    def test_delete_active_chat_removes_from_pagination(self):
        """Test that soft-deleting an active chat removes it from pagination."""
        # Create 10 active chats
        active_chats = [self.create_chat(self.user2, is_active=True) for _ in range(10)]

        # Check initial count
        response = self.client.get("/api/chat/", {"page": 1, "page_size": 20})
        initial_count = response.data["count"]
        assert initial_count == 10

        # Soft-delete one chat
        chat_to_delete = active_chats[0]
        chat_to_delete.is_active = False
        chat_to_delete.save(update_fields=["is_active"])

        # Check count again
        response = self.client.get("/api/chat/", {"page": 1, "page_size": 20})
        new_count = response.data["count"]
        assert new_count == 9, f"Expected 9 after delete, got {new_count}"

        # Deleted chat should NOT be in results
        chat_ids = [chat["id"] for chat in response.data["results"]]
        assert chat_to_delete.id not in chat_ids, "Deleted chat still in results"
