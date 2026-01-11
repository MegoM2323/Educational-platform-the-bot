# 📋 ПОЛНЫЙ КАТАЛОГ ВЫЯВЛЕННЫХ ПРОБЛЕМ

**Дата создания:** 2026-01-11  
**Статус:** Финальный  
**Всего проблем:** 26 (3 критических + 8 высоких + 15 средних)

---

## 🔴 КРИТИЧЕСКИЕ ПРОБЛЕМЫ (3)

| ID | Компонент | Проблема | Файл | Линия | Решение | Время | Статус |
|----|-----------|----------|------|-------|---------|-------|--------|
| **C1** | Accounts | Token creation race condition | `accounts/serializers.py` | 1777-1809 | Use `select_for_update()` + atomic | 2-3h | 🔴 URGENT |
| **C2** | Scheduling | Lesson conflict race condition | `scheduling/services/lesson_service.py` | 57-78 | Use `SELECT FOR UPDATE` | 3-4h | 🔴 URGENT |
| **C3** | Payments | Payment webhook security vulnerability | `payments/views.py` | 18, 63-114 | Add HMAC-SHA256 verification | 4-5h | 🔴 URGENT |

---

## 🟠 ВЫСОКИЕ ПРОБЛЕМЫ (8)

| ID | Компонент | Проблема | Файл | Риск | Решение | Время |
|----|-----------|----------|------|------|---------|-------|
| **H1** | Reports | N+1 queries in generation service | `reports/services/generation_service.py` | 401+ queries for 100 students | Use prefetch_related + Prefetch objects | 8-10h |
| **H2** | Chat | N+1 queries in contacts service | `chat/services/contacts_service.py` | 3 queries instead of 1 per user | Consolidate queries with subqueries | 4-5h |
| **H3** | Chat | Permission caching vulnerability | `chat/permissions.py` | Stale permissions for 60s | Immediate invalidation on block | 2-3h |
| **H4** | Chat | WebSocket connection race condition | `chat/consumers.py` | Zombie connections + memory leak | Explicit state machine + guards | 5-6h |
| **H5** | Chat | Heartbeat task memory leak | `chat/heartbeat.py` | Multiple tasks run simultaneously | Add `if self._task: raise RuntimeError()` | 1-2h |
| **H6** | Accounts | Profile orphaning in bulk operations | `accounts/*` + signals | User created but no profile | Explicit profile creation after bulk_create | 6-8h |
| **H7** | Reports | Export memory leak | `reports/services/analytics_export.py` | OOM killer for large exports | Use streaming library (xlsxwriter) | 4-5h |
| **H8** | Scheduling | Timezone handling inconsistency | `scheduling/models.py` | Wrong lesson times in UI | Proper timezone conversion in serializers | 6-8h |

---

## 🟡 СРЕДНИЕ ПРОБЛЕМЫ (15)

| ID | Компонент | Проблема | Файл | Риск | Решение | Время |
|----|-----------|----------|------|------|---------|-------|
| **M1** | Accounts | Missing db_index on User.role | `accounts/models.py` | Slow lookups | Add db_index=True | 1-2h |
| **M2** | Chat | Message content validation bypass | `chat/serializers.py` | Empty strings pass validation | Proper whitespace handling | 1-2h |
| **M3** | Reports | Multilevel cache inconsistency | `reports/cache/` | Stale data up to 5 minutes | Add cache versioning + tagging | 4-5h |
| **M4** | Accounts | Signal ordering dependency | `accounts/signals.py` | Race conditions in profile creation | Explicit ordering with dispatch_uid | 5-6h |
| **M5** | Chat | Missing atomicity in chat creation | `accounts/signals.py` (L439-600) | ChatRoom created but participants fails | Wrap in transaction.atomic() | 2-3h |
| **M6** | Scheduling | Status transition validation gap | `scheduling/models.py` | Invalid state transitions allowed | Add validation in serializer | 2-3h |
| **M7** | Chat | IDOR in message access | `chat/views.py` | Can enumerate message IDs | Add rate limiting + auth check | 2-3h |
| **M8** | Accounts | Plaintext telegram tokens | `accounts/models.py` | Security audit finding | Hash tokens + add rotation | 3-4h |
| **M9** | Accounts | Weak file upload validation | `accounts/models.py` | Can upload .jpg with PHP code | Add MIME type + extension validation | 2-3h |
| **M10** | Accounts | Incomplete error handling | `accounts/views.py` | Exception details leaked to client | Generic error messages | 3-4h |
| **M11** | Accounts | Missing rate limiting on password reset | `accounts/views.py` | Brute force attack possible | Add throttle_classes + Redis counter | 2-3h |
| **M12** | Accounts | Information disclosure in serializer | `accounts/serializers.py` | Inactive tutor data exposed | Check role before returning data | 1-2h |
| **M13** | Accounts | Missing pagination DoS protection | `accounts/views.py` | Large offset exhausts DB | Max offset limit + keyset pagination | 1-2h |
| **M14** | Reports | Cache invalidation race conditions | `reports/services` | Multiple requests create same report | Use cache.get_or_create() with lock | 6-8h |
| **M15** | Frontend | WebSocket memory leaks | `frontend/src/pages/dashboard/Chat.tsx` | 80MB memory growth per hour | Clear timeouts on unmount + proper deps | 4-5h |

---

## 📊 ПРОБЛЕМЫ ПО КОМПОНЕНТАМ

### Accounts System (6 проблем)

| ID | Проблема | Тип | Статус |
|----|----------|------|--------|
| C1 | Token creation race | Critical | 🔴 |
| H6 | Profile orphaning | High | 🟠 |
| M1 | Missing db_index role | Medium | 🟡 |
| M8 | Plaintext tokens | Medium | 🟡 |
| M9 | Weak file upload | Medium | 🟡 |
| M10 | Error handling | Medium | 🟡 |
| M11 | Rate limiting | Medium | 🟡 |
| M12 | Info disclosure | Medium | 🟡 |
| M13 | Pagination DoS | Medium | 🟡 |

---

### Chat System (6 проблем)

| ID | Проблема | Тип | Статус |
|----|----------|------|--------|
| H2 | N+1 contacts | High | 🟠 |
| H3 | Permission cache | High | 🟠 |
| H4 | WebSocket race | High | 🟠 |
| H5 | Heartbeat leak | High | 🟠 |
| M2 | Message validation | Medium | 🟡 |
| M5 | Signal atomicity | Medium | 🟡 |
| M7 | IDOR messages | Medium | 🟡 |

---

### Scheduling System (4 проблемы)

| ID | Проблема | Тип | Статус |
|----|----------|------|--------|
| C2 | Lesson conflict race | Critical | 🔴 |
| H8 | Timezone handling | High | 🟠 |
| M6 | Status transitions | Medium | 🟡 |

---

### Reports System (4 проблемы)

| ID | Проблема | Тип | Статус |
|----|----------|------|--------|
| H1 | N+1 queries | High | 🟠 |
| H7 | Export memory leak | High | 🟠 |
| M3 | Cache inconsistency | Medium | 🟡 |
| M14 | Cache race | Medium | 🟡 |

---

### Payments System (1 проблема)

| ID | Проблема | Тип | Статус |
|----|----------|------|--------|
| C3 | Webhook security | Critical | 🔴 |

---

### Frontend System (1 проблема)

| ID | Проблема | Тип | Статус |
|----|----------|------|--------|
| M15 | WebSocket memory | Medium | 🟡 |

---

## 🎯 МАТРИЦА РЕШЕНИЯ

### По приоритету

```
TIER 1: НЕМЕДЛЕННО (3 проблемы)
├─ C1: Token race (2-3h)
├─ C2: Lesson race (3-4h)
└─ C3: Webhook security (4-5h)
Total: 9-12h (3 разработчика параллельно)

TIER 2: СРОЧНО (8 проблем)
├─ H1-H8: (45-55h)
Total: 45-55h (3-4 разработчика параллельно)

TIER 3: ПЛАНИРУЕМЫЙ (15 проблем)
├─ M1-M15: (40-50h)
Total: 40-50h (2-3 разработчика)
```

### По компоненту

```
Accounts:    15-25h (2 разработчика)
Chat:        20-25h (2 разработчика)
Scheduling:  15-18h (1 разработчик)
Reports:     20-25h (1 разработчик)
Frontend:    12-15h (1 разработчик)
Database:    5-8h (DevOps)
```

---

## 📈 ОЦЕНКА ВЛИЯНИЯ

### Critical (должны быть исправлены)
- C1: Прямое влияние на безопасность сессий
- C2: Прямое влияние на корректность расписания
- C3: Прямое влияние на финансовую безопасность

### High (должны быть исправлены в течение 2-3 недель)
- H1-H2: 5-10x медленнее чем надо
- H3: Нарушение прав доступа на 60s
- H4-H5: Утечка памяти
- H6: Данные в несогласованном состоянии
- H7: OOM killer для больших отчётов
- H8: Неправильные времена в UI

### Medium (должны быть исправлены в течение месяца)
- M1-M15: Техдолг, безопасность, производительность

---

## ✅ VERIFICATION CHECKLIST

### Перед исправлением каждой проблемы

- [ ] Понимание root cause
- [ ] Написание воспроизводящего теста
- [ ] Реализация исправления
- [ ] Code review
- [ ] Тестирование на staging
- [ ] Performance baseline проверка
- [ ] Security audit (если применимо)
- [ ] Миграция данных (если применимо)
- [ ] Документирование изменений

### После исправления

- [ ] Метрики улучшились?
- [ ] Нет регрессий?
- [ ] Тесты passing?
- [ ] Документация обновлена?
- [ ] Deployment успешно?
- [ ] Мониторинг активен?

---

## 📞 QUESTIONS & ESCALATION

### Для каждой проблемы:

**C1 - Token Race:**
- Вопрос: Как долго токены должны жить?
- Зачем: Для определения TTL в исправлении
- Кто: Team Lead

**C2 - Lesson Race:**
- Вопрос: Нужна ли откат conflicting lessons или просто prevention?
- Зачем: Для определения стратегии обработки ошибок
- Кто: Product Manager

**C3 - Webhook:**
- Вопрос: Есть ли текущие fake webhooks в логах?
- Зачем: Для анализа security impact
- Кто: Security Team

---

## 📌 SUMMARY

**Всего выявлено:** 26 проблем
- Критических: 3 (требуют немедленного исправления)
- Высоких: 8 (требуют исправления в течение 2-3 недель)
- Средних: 15 (требуют исправления в течение месяца)

**Общее время:** 130-160 часов
**Рекомендуемая команда:** 4-5 разработчиков
**Текущая оценка качества:** 5.3/10
**Целевая оценка:** 8.1/10

**Успех:** Все критические проблемы исправлены → Production ready ✅

---

*Для деталей см. ARCHITECTURE_AUDIT_REPORT.md*  
*Для рецептов см. FIXES_IMPLEMENTATION_GUIDE.md*  
*Для action items см. QUICK_SUMMARY.md*
