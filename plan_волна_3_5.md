# 🎯 ПЛАН ВОЛН 3-5: REVIEW, TESTING, MEDIUM PRIORITY FIXES

**Статус:** 🔴 ГОТОВО К ЗАПУСКУ
**Волна 3:** Reviewer agents (code quality + security)
**Волна 4:** Tester agents (unit + integration + e2e)
**Волна 5:** Medium priority fixes (15 задач)

---

## ВОЛНА 3: REVIEWER AGENTS (6 агентов - параллельно)

### ✅ Task R1: Security Review for C1-C3
- **Тип:** reviewer
- **Фокус:** Security audit (token, payment, race conditions)
- **Файлы:** accounts/views.py, payments/views.py, scheduling/services/lesson_service.py
- **Проверить:** OWASP top 10, timing attacks, SQL injection, XSS
- **Время:** 2-3 часа

### ✅ Task R2: Architecture Review for C2-H8
- **Тип:** reviewer
- **Фокус:** Design patterns, race condition handling, transaction isolation
- **Файлы:** Все modified files от волны 1-2
- **Проверить:** SELECT FOR UPDATE, atomic(), signal design, state machine
- **Время:** 2-3 часа

### ✅ Task R3: Performance Review for H1, H7
- **Тип:** reviewer
- **Фокус:** Query optimization, memory usage, streaming
- **Файлы:** reports/services/generation_service.py, analytics_export.py
- **Проверить:** Prefetch patterns, N+1 queries (final check), memory metrics
- **Время:** 2 часа

### ✅ Task R4: Code Quality Review All
- **Тип:** reviewer
- **Фокус:** Code style, type hints, docstrings, test coverage
- **Файлы:** Все modified files
- **Проверить:** Black format, MyPy, test coverage > 90%, docstrings
- **Время:** 2-3 часа

### ✅ Task R5: WebSocket/Async Review H4-H5
- **Тип:** reviewer
- **Фокус:** Async patterns, state machine, memory management
- **Файлы:** chat/consumers.py, chat/heartbeat.py
- **Проверить:** Task cleanup, state transitions, no race conditions
- **Время:** 2 часа

### ✅ Task R6: Data Integrity Review H6
- **Тип:** reviewer
- **Фокус:** Bulk operations, transaction handling, profile lifecycle
- **Файлы:** accounts/services.py, signals.py
- **Проверить:** Orphaned users = 0, atomicity, cascading deletes
- **Время:** 2 часа

---

## ВОЛНА 5: MEDIUM PRIORITY FIXES (15 агентов - параллельно)

### M1: Missing db_index on User.role
- **Файл:** accounts/models.py
- **Тип:** Database migration
- **Время:** 1-2 часа
- **Что:** Добавить index на User.role для faster lookups

### M2: Message validation bypass
- **Файл:** chat/serializers.py
- **Тип:** Backend Python
- **Время:** 1-2 часа
- **Что:** Proper whitespace handling в message validation

### M3: Multilevel cache inconsistency
- **Файл:** reports/cache/multilevel.py
- **Тип:** Caching strategy
- **Время:** 4-5 часов
- **Что:** Унифицировать cache invalidation с tagging

### M4: Signal ordering dependency
- **Файл:** accounts/signals.py
- **Тип:** Backend Python
- **Время:** 5-6 часов
- **Что:** Явное ordering signals с dispatch_uid

### M5: Chat creation atomicity
- **Файл:** accounts/signals.py (L439-600)
- **Тип:** Backend Python + Transaction
- **Время:** 2-3 часа
- **Что:** Wrap chat creation в transaction.atomic()

### M6: Status transition validation
- **Файл:** scheduling/models.py + serializers.py
- **Тип:** Backend Python
- **Время:** 2-3 часа
- **Что:** Валидировать status transitions в serializer

### M7: IDOR in message access
- **Файл:** chat/views.py
- **Тип:** Security + Rate limiting
- **Время:** 2-3 часа
- **Что:** Add rate limiting на message enumeration

### M8: Plaintext telegram tokens
- **Файл:** accounts/models.py + tokenization
- **Тип:** Security
- **Время:** 3-4 часа
- **Что:** Hash tokens + token rotation

### M9: Weak file upload validation
- **Файл:** accounts/models.py
- **Тип:** Validation
- **Время:** 2-3 часа
- **Что:** MIME type + extension validation

### M10: Incomplete error handling
- **Файл:** accounts/views.py
- **Тип:** Error handling
- **Время:** 3-4 часа
- **Что:** Generic error messages, proper logging

### M11: Missing rate limiting on password reset
- **Файл:** accounts/views.py
- **Тип:** Security + Rate limiting
- **Время:** 2-3 часа
- **Что:** Add throttle_classes на password reset

### M12: Information disclosure in serializer
- **Файл:** accounts/serializers.py
- **Тип:** Security
- **Время:** 1-2 часа
- **Что:** Check role before returning sensitive data

### M13: Pagination DoS protection
- **Файл:** accounts/views.py
- **Тип:** Performance + Security
- **Время:** 1-2 часа
- **Что:** Max offset limit + keyset pagination

### M14: Cache invalidation race conditions
- **Файл:** reports/services/cache management
- **Тип:** Caching + Concurrency
- **Время:** 6-8 часов
- **Что:** Use cache.get_or_create() pattern

### M15: Frontend WebSocket memory leaks
- **Файл:** frontend/src/pages/dashboard/Chat.tsx
- **Тип:** Frontend TypeScript
- **Время:** 4-5 часов
- **Что:** Clear timeouts, useCallback deps, proper cleanup

---

## 🚀 ПАРАЛЛЕЛЬНАЯ АРХИТЕКТУРА ВОЛН 3 & 5

```
ВОЛНА 3 (Review - 6 агентов):
├─ reviewer_security ───────────────── (C1-C3 security)
├─ reviewer_architecture ───────────── (design patterns)
├─ reviewer_performance ────────────── (H1, H7)
├─ reviewer_quality ────────────────── (code style)
├─ reviewer_async ──────────────────── (H4-H5)
└─ reviewer_data_integrity ────────── (H6)
   ↓ (2-3 часа параллельно)
   ✅ APPROVAL для всех fixes

ВОЛНА 5 (Medium fixes - 15 агентов):
├─ coder_m1_index ──────────────────── (1-2h)
├─ coder_m2_validation ────────────── (1-2h)
├─ coder_m3_cache ──────────────────── (4-5h)
├─ coder_m4_signals ────────────────── (5-6h)
├─ coder_m5_atomicity ─────────────── (2-3h)
├─ coder_m6_status ───────────────── (2-3h)
├─ coder_m7_idor ──────────────────── (2-3h)
├─ coder_m8_tokens ───────────────── (3-4h)
├─ coder_m9_upload ───────────────── (2-3h)
├─ coder_m10_errors ──────────────── (3-4h)
├─ coder_m11_rate_limiting ────────── (2-3h)
├─ coder_m12_disclosure ──────────── (1-2h)
├─ coder_m13_pagination ──────────── (1-2h)
├─ coder_m14_cache_race ──────────── (6-8h)
└─ coder_m15_frontend_memory ─────── (4-5h)
   ↓ (40-50 часов параллельно)
   ✅ 15/15 medium issues FIXED

ВОЛНА 4 (Testing - после Волны 3):
├─ tester_c1_c2_c3 ────────────────── (concurrent, load)
├─ tester_h1_reports ───────────────── (performance)
├─ tester_h2_h3_chat ───────────────── (chat ops)
├─ tester_h4_h5_websocket ──────────── (async stability)
├─ tester_h6_accounts ───────────────── (bulk ops)
├─ tester_h7_h8_general ──────────────── (export, timezone)
└─ tester_m1_m15_medium ──────────── (medium fixes)
   ↓ (3-5 дней)
   ✅ ВСЕ ТЕСТЫ PASSING
```

---

## 📈 TIMELINE

```
Волна 3 (Review):       2-3 дня параллельно
Волна 4 (Testing):      3-5 дней параллельно
Волна 5 (Medium fixes): 3-4 дней параллельно
Волна 4 (Final testing): 2-3 дня

ИТОГО: ~10-12 дней до полного завершения всех 26 проблем
```

---

## ✅ ГОТОВО К ЗАПУСКУ!

Все планы готовы, все задачи определены.

**Следующий шаг:** Запустить 21 агента одновременно:
- 6 reviewer agents (волна 3)
- 15 coder agents для medium fixes (волна 5)

Потом запустим tester agents (волна 4) после approval от reviewers.
