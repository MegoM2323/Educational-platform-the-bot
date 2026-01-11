from unittest.mock import patch
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.test.utils import override_settings
from rest_framework.test import APIClient
from rest_framework import status

User = get_user_model()


@override_settings(DEBUG=True)
class ContactsListNPlusOneTestCase(TestCase):
    """Тесты для проверки N+1 query проблемы в ContactsListView"""

    def setUp(self):
        """Создать тестовые данные"""
        self.client = APIClient()
        self.student = User.objects.create_user(
            username="student1", password="pass", role="student", is_active=True
        )

    def test_contacts_list_uses_in_bulk_not_n_plus_1(self):
        """Проверить что ContactsListView использует in_bulk() для избежания N+1"""
        teachers = [
            User.objects.create_user(
                username=f"teacher{i}",
                password="pass",
                role="teacher",
                is_active=True,
                first_name=f"Teacher{i}",
                last_name=f"LastName{i}",
            )
            for i in range(10)
        ]

        accessible_dict = {teacher.id: {"has_chat": False, "chat_id": None} for teacher in teachers}

        self.client.force_authenticate(user=self.student)

        with patch(
            "chat.services.chat_service.ChatService.batch_get_accessible_contacts",
            return_value=accessible_dict,
        ):
            from django.test.utils import CaptureQueriesContext
            from django.db import connection

            with CaptureQueriesContext(connection) as queries:
                response = self.client.get("/api/chat/contacts/")

            self.assertEqual(response.status_code, status.HTTP_200_OK)
            self.assertEqual(response.data["count"], 10)

            query_count = len(queries)
            self.assertLess(
                query_count,
                3,
                f"Expected < 3 queries but got {query_count} queries:\n"
                + "\n".join([f"{i+1}. {q['sql'][:120]}..." for i, q in enumerate(queries)]),
            )

    def test_contacts_list_many_contacts_query_count(self):
        """Проверить N+1 fix для 50+ контактов"""
        teachers = [
            User.objects.create_user(
                username=f"teacher_{i}",
                password="pass",
                role="teacher",
                is_active=True,
                first_name=f"Teacher{i}",
                last_name=f"LastName{i}",
            )
            for i in range(50)
        ]

        accessible_dict = {teacher.id: {"has_chat": False, "chat_id": None} for teacher in teachers}

        self.client.force_authenticate(user=self.student)

        with patch(
            "chat.services.chat_service.ChatService.batch_get_accessible_contacts",
            return_value=accessible_dict,
        ):
            from django.test.utils import CaptureQueriesContext
            from django.db import connection

            with CaptureQueriesContext(connection) as queries:
                response = self.client.get("/api/chat/contacts/")

            self.assertEqual(response.status_code, status.HTTP_200_OK)
            self.assertEqual(response.data["count"], 50)

            query_count = len(queries)
            self.assertLess(
                query_count,
                3,
                f"Expected < 3 queries for 50 contacts but got {query_count} queries",
            )

            response_data = response.data["results"]
            self.assertEqual(len(response_data), 50)
            for contact in response_data:
                self.assertIn("id", contact)
                self.assertIn("full_name", contact)
                self.assertIn("role", contact)
                self.assertIn("has_existing_chat", contact)
                self.assertIn("chat_id", contact)
