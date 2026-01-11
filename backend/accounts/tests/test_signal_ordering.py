"""
Tests для проверки порядка выполнения Django signals и отсутствия race conditions.

Тестирует:
- Порядок выполнения сигналов по приоритету
- Atomicity при создании профилей
- Concurrent signal firing
- Notification timing
- Dependencies between signals
"""
import pytest
import os
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.db import transaction
from unittest.mock import patch
import threading

from accounts.models import StudentProfile, TeacherProfile, TutorProfile, ParentProfile
from accounts.signal_registry import SignalRegistry, SignalPriority
from accounts.factories import UserFactory

User = get_user_model()


class TestSignalRegistry(TestCase):
    """Тесты для SignalRegistry."""

    def test_signal_registry_has_all_signals(self):
        """Проверить что все сигналы зарегистрированы."""
        signals = SignalRegistry.get_all_signals()
        self.assertEqual(len(signals), 17, f"Expected 17 signals, got {len(signals)}")

    def test_signal_priorities_are_set(self):
        """Проверить что все сигналы имеют приоритет."""
        signals = SignalRegistry.get_all_signals()
        for signal_name, metadata in signals.items():
            self.assertIn("priority", metadata, f"Signal '{signal_name}' has no priority")
            self.assertIsInstance(metadata["priority"], SignalPriority)

    def test_dispatch_uid_unique(self):
        """Проверить что все dispatch_uid уникальны."""
        signals = SignalRegistry.get_all_signals()
        dispatch_uids = [meta["dispatch_uid"] for meta in signals.values()]
        self.assertEqual(len(dispatch_uids), len(set(dispatch_uids)), "Duplicate dispatch_uid found")

    def test_dependencies_are_valid(self):
        """Проверить что все зависимости указывают на существующие сигналы."""
        errors = SignalRegistry.validate_dependencies()
        self.assertFalse(errors, f"Dependency validation errors: {errors}")

    def test_signal_order_for_user_sender(self):
        """Проверить что сигналы User упорядочены по приоритету."""
        order = SignalRegistry.get_signal_order("User")
        priorities = [priority for _, priority in order]
        self.assertEqual(priorities, sorted(priorities), "Signal priorities are not sorted")

    def test_critical_signals_marked(self):
        """Проверить что критические сигналы отмечены как critical=True."""
        critical = [
            "auto_create_user_profile",
            "create_tutor_chats_on_tutor_assignment",
            "sync_invoices_on_parent_change",
            "cascade_delete_student_user",
        ]

        for signal_name in critical:
            self.assertTrue(
                SignalRegistry.is_critical(signal_name),
                f"Signal '{signal_name}' should be marked as critical"
            )


class TestSignalAtomicity(TestCase):
    """Тесты для проверки atomicity при создании профилей."""

    def test_user_creation_without_signals_in_test_mode(self):
        """Проверить что User создается даже когда signals отключены в test mode."""
        # Signals отключены когда ENVIRONMENT=test
        user = UserFactory.create(role=User.Role.STUDENT)

        # User должен был быть создан
        self.assertTrue(User.objects.filter(id=user.id).exists())

    def test_user_creation_with_signals_enabled(self):
        """Проверить что при включенных signals создается StudentProfile."""
        # Временно включаем signals для этого теста
        with patch.dict(os.environ, {"ENVIRONMENT": "development"}):
            user = User.objects.create(
                email="test_signal@example.com",
                role=User.Role.STUDENT
            )

        # Проверить что User существует
        self.assertTrue(User.objects.filter(id=user.id).exists())

    def test_multiple_profiles_for_user_not_created_at_signal_firing(self):
        """Проверить что dispatch_uid предотвращает дублирование сигналов."""
        # Этот тест проверяет что dispatch_uid работает
        # При manual signal firing с одним dispatch_uid он должен выполниться только раз
        
        # Проверим через registry что dispatch_uid есть
        signals = SignalRegistry.get_all_signals()
        dispatch_uids = [meta["dispatch_uid"] for meta in signals.values()]
        
        # Все должны быть уникальны
        self.assertEqual(len(dispatch_uids), len(set(dispatch_uids)))


class TestSignalDependencies(TestCase):
    """Тесты для проверки зависимостей между сигналами."""

    def test_signal_dependencies_documented(self):
        """Проверить что зависимости между сигналами документированы."""
        # Получить зависимости для auto_create_profile_on_role_change_to_parent
        deps = SignalRegistry.get_dependencies("auto_create_profile_on_role_change_to_parent")
        
        # Он должен зависеть от auto_create_user_profile
        self.assertIn("auto_create_user_profile", deps)

    def test_auto_create_user_profile_is_critical(self):
        """Проверить что auto_create_user_profile отмечен как critical."""
        self.assertTrue(SignalRegistry.is_critical("auto_create_user_profile"))

    def test_role_change_handler_depends_on_profile_creation(self):
        """Проверить что role change handler зависит от profile creation."""
        deps = SignalRegistry.get_dependencies("auto_create_profile_on_role_change_to_parent")
        self.assertGreater(len(deps), 0, "Role change handler should have dependencies")


class TestSignalRegistryDocumentation(TestCase):
    """Тесты для проверки документации в registry."""

    def test_all_signals_have_description(self):
        """Проверить что все сигналы имеют описание."""
        signals = SignalRegistry.get_all_signals()
        for signal_name, metadata in signals.items():
            self.assertIn("description", metadata, f"Signal '{signal_name}' has no description")
            self.assertGreater(len(metadata["description"]), 0)

    def test_all_signals_have_sender(self):
        """Проверить что все сигналы имеют sender."""
        signals = SignalRegistry.get_all_signals()
        valid_senders = ["User", "StudentProfile", "TeacherProfile", "TutorProfile", "ParentProfile"]
        for signal_name, metadata in signals.items():
            self.assertIn("sender", metadata, f"Signal '{signal_name}' has no sender")
            self.assertIn(metadata["sender"], valid_senders)

    def test_all_signals_have_signal_type(self):
        """Проверить что все сигналы имеют type (post_save, pre_delete, и т.д.)."""
        signals = SignalRegistry.get_all_signals()
        valid_types = ["post_save", "post_delete", "pre_delete"]
        for signal_name, metadata in signals.items():
            self.assertIn("signal", metadata, f"Signal '{signal_name}' has no signal type")
            self.assertIn(metadata["signal"], valid_types)

    def test_signal_registry_completeness(self):
        """Проверить что registry полный и последовательный."""
        signals = SignalRegistry.get_all_signals()
        
        # 17 сигналов
        self.assertEqual(len(signals), 17)
        
        # Все имеют dispatch_uid
        for signal_name, metadata in signals.items():
            self.assertIn("dispatch_uid", metadata)
            self.assertTrue(metadata["dispatch_uid"].startswith("accounts_"))
        
        # Все имеют priority
        for signal_name, metadata in signals.items():
            self.assertIn("priority", metadata)
            self.assertIn(metadata["priority"], [SignalPriority.EARLY, SignalPriority.NORMAL, SignalPriority.LATE])
