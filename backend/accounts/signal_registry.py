"""
Signal registry для управления порядком выполнения Django signals в accounts.

Определяет явный порядок сигналов, их приоритеты и зависимости.
Решает проблему race conditions при создании профилей.
"""
from enum import IntEnum
from typing import Dict, List, Tuple, Any


class SignalPriority(IntEnum):
    """
    Приоритеты сигналов для управления порядком выполнения.

    Меньшие значения выполняются раньше.
    """

    EARLY = 10  # Системные операции (логирование, валидация)
    NORMAL = 50  # Основная логика (создание профилей, обновления)
    LATE = 90  # Побочные эффекты (уведомления, кэш, индексирование)


class SignalRegistry:
    """
    Реестр всех Django signals в accounts с документированными зависимостями.

    Использует dispatch_uid для гарантированного уникального выполнения.
    Документирует порядок выполнения и предотвращает race conditions.
    """

    # Signal definitions with priority and dispatch_uid
    SIGNALS: Dict[str, Dict[str, Any]] = {
        # User post_save signals - ORDERED BY PRIORITY
        "auto_create_user_profile": {
            "signal": "post_save",
            "sender": "User",
            "priority": SignalPriority.NORMAL,
            "dispatch_uid": "accounts_auto_create_user_profile",
            "description": "Создание профилей при создании пользователя",
            "depends_on": [],
            "critical": True,
        },
        "auto_create_profile_on_role_change_to_parent": {
            "signal": "post_save",
            "sender": "User",
            "priority": SignalPriority.NORMAL,
            "dispatch_uid": "accounts_auto_create_profile_on_role_change_to_parent",
            "description": "Создание ParentProfile при смене роли на PARENT",
            "depends_on": ["auto_create_user_profile"],
            "critical": True,
        },
        "auto_create_notification_settings": {
            "signal": "post_save",
            "sender": "User",
            "priority": SignalPriority.NORMAL,
            "dispatch_uid": "accounts_auto_create_notification_settings",
            "description": "Создание NotificationSettings для нового пользователя",
            "depends_on": ["auto_create_user_profile"],
            "critical": False,
        },
        "log_user_creation_or_update": {
            "signal": "post_save",
            "sender": "User",
            "priority": SignalPriority.LATE,
            "dispatch_uid": "accounts_log_user_creation_or_update",
            "description": "Логирование операций с пользователем (audit)",
            "depends_on": ["auto_create_user_profile"],
            "critical": False,
        },
        # StudentProfile signals
        "log_student_profile_creation": {
            "signal": "post_save",
            "sender": "StudentProfile",
            "priority": SignalPriority.LATE,
            "dispatch_uid": "accounts_log_student_profile_creation",
            "description": "Логирование создания StudentProfile",
            "depends_on": [],
            "critical": False,
        },
        "create_tutor_chats_on_tutor_assignment": {
            "signal": "post_save",
            "sender": "StudentProfile",
            "priority": SignalPriority.NORMAL,
            "dispatch_uid": "accounts_create_tutor_chats_on_tutor_assignment",
            "description": "Создание chat rooms при назначении тьютора",
            "depends_on": [],
            "critical": True,
        },
        "sync_invoices_on_parent_change": {
            "signal": "post_save",
            "sender": "StudentProfile",
            "priority": SignalPriority.NORMAL,
            "dispatch_uid": "accounts_sync_invoices_on_parent_change",
            "description": "Синхронизация Invoice.parent при изменении родителя",
            "depends_on": [],
            "critical": True,
        },
        # TeacherProfile signals
        "log_teacher_profile_creation": {
            "signal": "post_save",
            "sender": "TeacherProfile",
            "priority": SignalPriority.LATE,
            "dispatch_uid": "accounts_log_teacher_profile_creation",
            "description": "Логирование создания TeacherProfile",
            "depends_on": [],
            "critical": False,
        },
        # TutorProfile signals
        "log_tutor_profile_creation": {
            "signal": "post_save",
            "sender": "TutorProfile",
            "priority": SignalPriority.LATE,
            "dispatch_uid": "accounts_log_tutor_profile_creation",
            "description": "Логирование создания TutorProfile",
            "depends_on": [],
            "critical": False,
        },
        # ParentProfile signals
        "log_parent_profile_creation": {
            "signal": "post_save",
            "sender": "ParentProfile",
            "priority": SignalPriority.LATE,
            "dispatch_uid": "accounts_log_parent_profile_creation",
            "description": "Логирование создания ParentProfile",
            "depends_on": [],
            "critical": False,
        },
        # Delete signals
        "log_student_profile_deletion": {
            "signal": "post_delete",
            "sender": "StudentProfile",
            "priority": SignalPriority.LATE,
            "dispatch_uid": "accounts_log_student_profile_deletion",
            "description": "Логирование удаления StudentProfile",
            "depends_on": [],
            "critical": False,
        },
        "cascade_delete_student_user": {
            "signal": "post_delete",
            "sender": "StudentProfile",
            "priority": SignalPriority.EARLY,
            "dispatch_uid": "accounts_cascade_delete_student_user",
            "description": "Каскадное удаление User при удалении StudentProfile",
            "depends_on": [],
            "critical": True,
        },
        "log_teacher_profile_deletion": {
            "signal": "post_delete",
            "sender": "TeacherProfile",
            "priority": SignalPriority.LATE,
            "dispatch_uid": "accounts_log_teacher_profile_deletion",
            "description": "Логирование удаления TeacherProfile",
            "depends_on": [],
            "critical": False,
        },
        "log_tutor_profile_deletion": {
            "signal": "post_delete",
            "sender": "TutorProfile",
            "priority": SignalPriority.LATE,
            "dispatch_uid": "accounts_log_tutor_profile_deletion",
            "description": "Логирование удаления TutorProfile",
            "depends_on": [],
            "critical": False,
        },
        "log_parent_profile_deletion": {
            "signal": "post_delete",
            "sender": "ParentProfile",
            "priority": SignalPriority.LATE,
            "dispatch_uid": "accounts_log_parent_profile_deletion",
            "description": "Логирование удаления ParentProfile",
            "depends_on": [],
            "critical": False,
        },
        # Pre-delete signals
        "log_user_deletion": {
            "signal": "pre_delete",
            "sender": "User",
            "priority": SignalPriority.EARLY,
            "dispatch_uid": "accounts_log_user_deletion",
            "description": "Логирование удаления User (перед удалением)",
            "depends_on": [],
            "critical": False,
        },
        # Deactivation signals
        "invalidate_chat_cache_on_deactivation": {
            "signal": "post_save",
            "sender": "User",
            "priority": SignalPriority.LATE,
            "dispatch_uid": "accounts_invalidate_chat_cache_on_deactivation",
            "description": "Инвалидация кэша при деактивации пользователя",
            "depends_on": [],
            "critical": False,
        },
    }

    @classmethod
    def get_signal_order(cls, sender: str) -> List[Tuple[str, int]]:
        """
        Получить упорядоченный список сигналов для конкретного sender.

        Args:
            sender: Имя модели (User, StudentProfile, etc.)

        Returns:
            Список кортежей (dispatch_uid, priority) упорядоченный по priority
        """
        signals: List[Tuple[str, str, int]] = [
            (name, meta["dispatch_uid"], int(meta["priority"]))
            for name, meta in cls.SIGNALS.items()
            if meta["sender"] == sender
        ]
        # Сортируем по приоритету (меньше = раньше)
        signals.sort(key=lambda x: x[2])
        return [(uid, priority) for _, uid, priority in signals]

    @classmethod
    def get_dependencies(cls, signal_name: str) -> List[str]:
        """
        Получить список сигналов, от которых зависит данный сигнал.

        Args:
            signal_name: Имя сигнала

        Returns:
            Список имен зависимых сигналов
        """
        if signal_name not in cls.SIGNALS:
            return []
        return cls.SIGNALS[signal_name].get("depends_on", [])

    @classmethod
    def is_critical(cls, signal_name: str) -> bool:
        """
        Проверить, является ли сигнал критическим для целостности данных.

        Args:
            signal_name: Имя сигнала

        Returns:
            True если сигнал критический
        """
        if signal_name not in cls.SIGNALS:
            return False
        return cls.SIGNALS[signal_name].get("critical", False)

    @classmethod
    def get_all_signals(cls) -> Dict[str, Dict[str, Any]]:
        """
        Получить все зарегистрированные сигналы.

        Returns:
            Словарь всех сигналов с их метаинформацией
        """
        return cls.SIGNALS.copy()

    @classmethod
    def validate_dependencies(cls) -> List[str]:
        """
        Валидировать граф зависимостей сигналов.

        Returns:
            Список ошибок (пусто если все OK)
        """
        errors = []

        for signal_name, metadata in cls.SIGNALS.items():
            for dep in metadata.get("depends_on", []):
                if dep not in cls.SIGNALS:
                    errors.append(
                        f"Signal '{signal_name}' зависит от неизвестного сигнала '{dep}'"
                    )
                elif cls.SIGNALS[dep]["sender"] != metadata["sender"]:
                    errors.append(
                        f"Signal '{signal_name}' и его зависимость '{dep}' имеют разные senders"
                    )

        return errors


# Константы для использования в signals.py
DISPATCH_UID_PREFIX = "accounts_"
