# 🎯 ПЛАН ИСПРАВЛЕНИЯ - THE_BOT PLATFORM

**Дата создания:** 2026-01-11
**Статус:** ✅ АКТИВНЫЙ - ЗАПУЩЕНА ПАРАЛЛЕЛЬНАЯ РАБОТА
**Всего задач:** 26 проблем

---

## ВОЛНА 1: КРИТИЧЕСКИЕ ПРОБЛЕМЫ (3 задачи - PARALLEL)

### ✅ Задача C1: Token Race Condition Fix
- **Файл:** `backend/accounts/serializers.py` (L1777-1809)
- **Тип:** Backend Python
- **Зависимостей:** Нет
- **Сложность:** Easy (2-3 часа)
- **Статус:** 🔴 ОЧЕРЕДЬ → В РАБОТЕ
- **Агент:** coder_c1_token_race
- **Что делать:**
  1. Прочитать L1777-1809 в serializers.py
  2. Добавить select_for_update() + atomic
  3. Написать race condition test
  4. Code review + merge

### ✅ Задача C2: Lesson Conflict Race Condition Fix
- **Файл:** `backend/scheduling/services/lesson_service.py` (L57-78)
- **Тип:** Backend Python + Migration
- **Зависимостей:** Нет
- **Сложность:** Medium (3-4 часа)
- **Статус:** 🔴 ОЧЕРЕДЬ → В РАБОТЕ
- **Агент:** coder_c2_lesson_race
- **Что делать:**
  1. Добавить SELECT FOR UPDATE в _check_time_conflicts
  2. Создать миграцию для atomicity
  3. Написать concurrent test
  4. Code review + merge

### ✅ Задача C3: Payment Webhook Security Fix
- **Файл:** `backend/payments/views.py` (L18, L63-114)
- **Тип:** Backend Python + Security
- **Зависимостей:** Нет
- **Сложность:** Medium (4-5 часов)
- **Статус:** 🔴 ОЧЕРЕДЬ → В РАБОТЕ
- **Агент:** coder_c3_webhook_security
- **Что делать:**
  1. Добавить HMAC-SHA256 verification
  2. Добавить rate limiting
  3. Сделать webhook atomic
  4. Написать security tests
  5. Code review + merge

---

## ВОЛНА 2: ВЫСОКИЕ ПРИОРИТЕТЫ (8 задач - PARALLEL)

### ✅ Задача H1: N+1 Queries in Reports
- **Файл:** `backend/reports/services/generation_service.py` (L27-100)
- **Тип:** Backend Python + Query Optimization
- **Зависимостей:** Нет
- **Сложность:** High (8-10 часов)
- **Статус:** 🔴 ОЧЕРЕДЬ → В РАБОТЕ
- **Агент:** coder_h1_reports_optimization

### ✅ Задача H2: N+1 in Chat Contacts Service
- **Файл:** `backend/chat/services/contacts_service.py` (L12-79)
- **Тип:** Backend Python
- **Зависимостей:** Нет
- **Сложность:** Medium (4-5 часов)
- **Статус:** 🔴 ОЧЕРЕДЬ → В РАБОТЕ
- **Агент:** coder_h2_chat_contacts

### ✅ Задача H3: Permission Caching Vulnerability
- **Файл:** `backend/chat/permissions.py` (L152-194)
- **Тип:** Backend Python
- **Зависимостей:** Нет
- **Сложность:** Easy (2-3 часа)
- **Статус:** 🔴 ОЧЕРЕДЬ → В РАБОТЕ
- **Агент:** coder_h3_permission_cache

### ✅ Задача H4: WebSocket Connection Race Condition
- **Файл:** `backend/chat/consumers.py` (L42-98)
- **Тип:** Backend Python + Async
- **Зависимостей:** Нет
- **Сложность:** Medium (5-6 часов)
- **Статус:** 🔴 ОЧЕРЕДЬ → В РАБОТЕ
- **Агент:** coder_h4_websocket_race

### ✅ Задача H5: Heartbeat Memory Leak
- **Файл:** `backend/chat/heartbeat.py` (L29-60)
- **Тип:** Backend Python
- **Зависимостей:** Нет
- **Сложность:** Easy (1-2 часа)
- **Статус:** 🔴 ОЧЕРЕДЬ → В РАБОТЕ
- **Агент:** coder_h5_heartbeat_leak

### ✅ Задача H6: Profile Orphaning in Bulk Operations
- **Файл:** `backend/accounts/*` (signals + bulk_create)
- **Тип:** Backend Python
- **Зависимостей:** Нет (или зависит от C1, но можно параллельно)
- **Сложность:** Medium (6-8 часов)
- **Статус:** 🔴 ОЧЕРЕДЬ → В РАБОТЕ
- **Агент:** coder_h6_profile_orphaning

### ✅ Задача H7: Export Memory Leak
- **Файл:** `backend/reports/services/analytics_export.py`
- **Тип:** Backend Python + Library upgrade
- **Зависимостей:** Нет
- **Сложность:** Medium (4-5 часов)
- **Статус:** 🔴 ОЧЕРЕДЬ → В РАБОТЕ
- **Агент:** coder_h7_export_memory

### ✅ Задача H8: Timezone Handling Fix
- **Файл:** `backend/scheduling/models.py` (L159-178)
- **Тип:** Backend Python
- **Зависимостей:** Может зависеть от C2, но независимо исправляется
- **Сложность:** Medium (6-8 часов)
- **Статус:** 🔴 ОЧЕРЕДЬ → В РАБОТЕ
- **Агент:** coder_h8_timezone_fix

---

## ВОЛНА 3: СРЕДНИЕ ПРИОРИТЕТЫ (15 задач - PARALLEL)

### ✅ M1-M7: Database & Security Fixes
- M1: Missing db_index on User.role
- M2: Message validation bypass
- M3: Cache inconsistency
- M4: Signal ordering
- M5: Chat creation atomicity
- M6: Status transition validation
- M7: IDOR in messages
- **Статус:** 🔴 В ОЧЕРЕДИ (запущу после волны 2)

### ✅ M8-M15: Accounts & Frontend
- M8: Plaintext tokens
- M9: File upload validation
- M10: Error handling
- M11: Rate limiting
- M12: Info disclosure
- M13: Pagination DoS
- M14: Cache invalidation race
- M15: Frontend WebSocket memory
- **Статус:** 🔴 В ОЧЕРЕДИ (запущу после волны 2)

---

## 🚀 ПАРАЛЛЕЛЬНАЯ АРХИТЕКТУРА

```
ВОЛНА 1 (Критические - 3 agenta):
├─ coder_c1_token_race ────────────────── (2-3h)
├─ coder_c2_lesson_race ───────────────── (3-4h)
└─ coder_c3_webhook_security ──────────── (4-5h)
   ↓
   ПАРАЛЛЕЛЬНО: 3 reviewer agenta + 3 tester agenta
   ↓
   MERGE ✅ (Неделя 1-2)

ВОЛНА 2 (Высокие - 8 agentов):
├─ coder_h1_reports_optimization ──────── (8-10h)
├─ coder_h2_chat_contacts ─────────────── (4-5h)
├─ coder_h3_permission_cache ──────────── (2-3h)
├─ coder_h4_websocket_race ────────────── (5-6h)
├─ coder_h5_heartbeat_leak ────────────── (1-2h)
├─ coder_h6_profile_orphaning ─────────── (6-8h)
├─ coder_h7_export_memory ─────────────── (4-5h)
└─ coder_h8_timezone_fix ──────────────── (6-8h)
   ↓
   ПАРАЛЛЕЛЬНО: 8 reviewer agentов + 8 tester agentов
   ↓
   MERGE ✅ (Неделя 3-4)

ВОЛНА 3 (Средние - 15 agentов):
├─ coder_m1_through_m15 ───────────────── (40-50h total)
   ↓
   ПАРАЛЛЕЛЬНО: 15 reviewer agentов + 15 tester agentов
   ↓
   MERGE ✅ (Неделя 5-6)
```

---

## 📊 РЕСУРСЫ

**Параллельные coder agenta:**
- Волна 1: 3 agenta
- Волна 2: 8 agenta
- Волна 3: 15 agenta
- **ИТОГО:** 26 независимых codera (если все параллельно)

**Reviewer agenta (после каждой волны):**
- Волна 1: 3 reviewer агента (security, architecture, tests)
- Волна 2: 5-8 reviewer агентов (по компонентам)
- Волна 3: 5 reviewer агентов (по категориям)

**Tester agenta (после review):**
- Волна 1: 3 tester агента
- Волна 2: 5-8 tester агентов
- Волна 3: 5 tester агентов

---

## ✅ УСПЕШНЫЕ КРИТЕРИИ

### Для каждой задачи:
- [ ] Код написан без ошибок
- [ ] Все тесты passing
- [ ] Code review approved
- [ ] Metrics улучшились
- [ ] No regressions
- [ ] Документирован в git commit

### Для каждой волны:
- [ ] Все задачи в волне completed
- [ ] Все тесты passing
- [ ] Ready to staging deploy
- [ ] Performance baseline verified
- [ ] Security audit passed

---

## 📈 PROGRESS TRACKING

| Волна | Статус | Started | In Progress | Review | Testing | Done |
|-------|--------|---------|------------|--------|---------|------|
| **1: Критические** | 🔴 ACTIVE | ✅ | ⏳ | ⏳ | ⏳ | ⏳ |
| **2: Высокие** | 🔴 QUEUED | ⏳ | ⏳ | ⏳ | ⏳ | ⏳ |
| **3: Средние** | 🔴 QUEUED | ⏳ | ⏳ | ⏳ | ⏳ | ⏳ |

---

## 🎯 NEXT STEPS

**СЕЙЧАС (этот момент):**
- Запустить 3 coder agenta для волны 1 (C1, C2, C3)
- Запустить 8 coder agentов для волны 2 (H1-H8)
- Запустить первых reviewer agentов для code review

**РЕЗУЛЬТАТ:**
- Все 11 agentов работают ПАРАЛЛЕЛЬНО
- Время исправления сокращается в 5-10 раз!
- Все критические + высокие проблемы решены за 1-2 недели

---

## 📌 КЛЮЧЕВЫЕ МОМЕНТЫ

1. **ПАРАЛЛЕЛЬНОСТЬ** - главное преимущество
   - 26 agentов одновременно > 1 agent последовательно
   - Независимые задачи = max parallelism

2. **КАЧЕСТВО CONTROL** - reviewer + tester на каждый fix
   - Нет кода без review
   - Нет code без тестов

3. **МОНИТОРИНГ** - отслеживаем progress
   - Status table выше
   - Каждый agent報告 progress
   - Metrics улучшаются в real-time

4. **TIMELINE**
   - Волна 1 (критические): 1-2 недели
   - Волна 2 (высокие): +2-3 недели
   - Волна 3 (средние): +2-3 недели
   - **ИТОГО:** 6-8 недель (вместо 4-6 месяцев!)

---

**ГОТОВО К ЗАПУСКУ! 🚀**

Начинаем с волны 1 (3 agenta) + волна 2 (8 agentов) = 11 agentов одновременно!
