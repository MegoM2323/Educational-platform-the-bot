# 🛠️ РУКОВОДСТВО ПО РЕАЛИЗАЦИИ ИСПРАВЛЕНИЙ

## C1: Fix Token Creation Race Condition

### Файл: `backend/accounts/serializers.py`

**ДО:**
```python
# Line 1777-1809
def create(self, validated_data):
    user = User.objects.create_user(
        email=validated_data['email'],
        password=validated_data['password'],
        role=validated_data.get('role', User.Role.STUDENT),
    )

    # RACE CONDITION!
    token, created = Token.objects.get_or_create(user=user)
    if not created:
        token.delete()
        token = Token.objects.create(user=user)

    return user
```

**ПОСЛЕ:**
```python
def create(self, validated_data):
    with transaction.atomic():
        user = User.objects.create_user(
            email=validated_data['email'],
            password=validated_data['password'],
            role=validated_data.get('role', User.Role.STUDENT),
        )

        # Atomic token management
        user = User.objects.select_for_update().get(pk=user.pk)
        Token.objects.filter(user=user).delete()
        token = Token.objects.create(user=user)

    return user
```

**Тест:**
```python
# backend/accounts/tests/test_token_race_condition.py
import threading
from django.test import TestCase
from rest_framework.authtoken.models import Token
from accounts.models import User

class TokenRaceConditionTest(TestCase):
    def test_concurrent_token_creation(self):
        """Ensure no duplicate tokens for concurrent logins"""
        email = "test@example.com"
        password = "secure_password"

        tokens = []
        errors = []

        def create_and_get_token():
            try:
                from django.contrib.auth import authenticate
                from accounts.serializers import UserCreateSerializer

                serializer = UserCreateSerializer(data={
                    'email': email,
                    'password': password,
                })
                if serializer.is_valid():
                    user = serializer.save()
                    token = Token.objects.get(user=user)
                    tokens.append(token.key)
            except Exception as e:
                errors.append(str(e))

        # Run concurrent creates
        threads = [threading.Thread(target=create_and_get_token) for _ in range(5)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        # Assert no errors and only one token
        self.assertEqual(len(errors), 0)

        user = User.objects.get(email=email)
        tokens = Token.objects.filter(user=user)
        self.assertEqual(tokens.count(), 1)

        # All requests should have gotten same token
        self.assertEqual(len(set(tokens)), 1)
```

---

## C2: Fix Lesson Conflict Race Condition

### Файл: `backend/scheduling/services/lesson_service.py`

**ДО:**
```python
# Line 57-78
@transaction.atomic
def create_lesson(self, teacher, student, date, start_time, end_time):
    # Check conflicts (vulnerable to race)
    conflicts = Lesson.objects.filter(
        Q(teacher=teacher) | Q(student=student),
        date=date,
        start_time__lt=end_time,
        end_time__gt=start_time,
        status__in=['pending', 'confirmed']
    )

    if conflicts.exists():
        raise ValidationError("Time conflict exists")

    # CREATE (can still race!)
    return Lesson.objects.create(
        teacher=teacher,
        student=student,
        date=date,
        start_time=start_time,
        end_time=end_time,
    )
```

**ПОСЛЕ:**
```python
@transaction.atomic
def create_lesson(self, teacher, student, date, start_time, end_time):
    """Create lesson with guaranteed conflict-free guarantee"""

    with transaction.atomic():
        # Lock teacher and student to prevent concurrent updates
        teacher = User.objects.select_for_update().get(pk=teacher.pk)
        if student:
            student = User.objects.select_for_update().get(pk=student.pk)

        # Check conflicts with lock held
        if self._has_time_conflict(teacher, date, start_time, end_time):
            raise ValidationError("Time conflict exists")

        if student and self._has_time_conflict(student, date, start_time, end_time):
            raise ValidationError("Time conflict exists for student")

        # Create with lock still held
        lesson = Lesson.objects.create(
            teacher=teacher,
            student=student,
            date=date,
            start_time=start_time,
            end_time=end_time,
        )

    return lesson

def _has_time_conflict(self, user, date, start_time, end_time):
    """Check if user has conflicting lessons"""
    from django.db.models import Q

    conflicts = Lesson.objects.filter(
        Q(teacher=user) | Q(student=user),
        date=date,
        start_time__lt=end_time,
        end_time__gt=start_time,
        status__in=['pending', 'confirmed']
    ).exists()

    return conflicts
```

**Миграция:**
```python
# backend/scheduling/migrations/0024_select_for_update_optimization.py
from django.db import migrations

class Migration(migrations.Migration):
    dependencies = [
        ('scheduling', '0023_previous_migration'),
    ]

    operations = [
        # No schema changes needed, just behavior change
        migrations.RunPython(
            code=lambda apps, schema_editor: None,  # Forward
            reverse=lambda apps, schema_editor: None,  # Reverse
        )
    ]
```

**Тест:**
```python
# backend/scheduling/tests/test_lesson_race_condition.py
import threading
from django.test import TestCase, TransactionTestCase
from django.core.exceptions import ValidationError
from scheduling.models import Lesson, Subject
from accounts.models import User

class LessonRaceConditionTest(TransactionTestCase):
    """Use TransactionTestCase to test actual DB behavior"""

    def setUp(self):
        self.subject = Subject.objects.create(name="Math")
        self.teacher = User.objects.create_user(
            email="teacher@test.com",
            password="secure",
            role=User.Role.TEACHER
        )
        self.student = User.objects.create_user(
            email="student@test.com",
            password="secure",
            role=User.Role.STUDENT
        )

        from scheduling.services.lesson_service import LessonService
        self.lesson_service = LessonService()

    def test_concurrent_lesson_creation_no_conflicts(self):
        """Two concurrent creates with same time should only allow one"""
        import datetime
        from django.utils import timezone

        date = timezone.now().date()
        start_time = datetime.time(10, 0)
        end_time = datetime.time(11, 0)

        results = {'success': 0, 'errors': 0, 'lessons': []}
        lock = threading.Lock()

        def create_lesson():
            try:
                lesson = self.lesson_service.create_lesson(
                    self.teacher,
                    self.student,
                    date,
                    start_time,
                    end_time
                )
                with lock:
                    results['success'] += 1
                    results['lessons'].append(lesson.id)
            except ValidationError:
                with lock:
                    results['errors'] += 1

        # Try to create lesson 3 times concurrently
        threads = [threading.Thread(target=create_lesson) for _ in range(3)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()

        # Verify exactly 1 succeeded and 2 got conflict error
        self.assertEqual(results['success'], 1)
        self.assertEqual(results['errors'], 2)

        # Verify only 1 lesson exists
        lessons = Lesson.objects.filter(
            teacher=self.teacher,
            date=date,
            start_time=start_time
        )
        self.assertEqual(lessons.count(), 1)
```

---

## C3: Fix Payment Webhook Security

### Файл: `backend/payments/views.py`

**ДО:**
```python
# Line 18, 63-114
@csrf_exempt
def yookassa_webhook(request):
    """Handle payment webhook from Yookassa"""

    if request.method != 'POST':
        return HttpResponseForbidden()

    # IP check (can be spoofed!)
    if not verify_yookassa_ip(request):
        return HttpResponseForbidden()

    # Process webhook without further verification
    try:
        data = json.loads(request.body)
        payment_id = data['event']['data']['id']
        payment = Payment.objects.get(yookassa_payment_id=payment_id)

        if data['event']['type'] == 'payment.succeeded':
            payment.status = 'succeeded'
            payment.save()
            # ... update order, send emails
    except Exception as e:
        logger.error(f"Webhook error: {e}")
        return Response({'error': str(e)}, status=500)

    return Response({'success': True})
```

**ПОСЛЕ:**
```python
import hmac
import hashlib
from django.views.decorators.http import require_http_methods
from django.views.decorators.csrf import csrf_exempt
from django.db import transaction
from django.conf import settings

@csrf_exempt
@require_http_methods(["POST"])
def yookassa_webhook(request):
    """Handle payment webhook from Yookassa with proper security"""

    # Step 1: Verify IP (defense in depth)
    if not _verify_yookassa_ip(request):
        logger.warning(f"Webhook from unauthorized IP: {_get_client_ip(request)}")
        return HttpResponseForbidden("IP not authorized")

    # Step 2: Get signature from headers
    signature = request.headers.get('Webhook-Signature', '')
    if not signature:
        logger.warning("Webhook request missing Webhook-Signature header")
        return HttpResponseForbidden("Missing signature")

    # Step 3: Verify HMAC-SHA256 signature
    body = request.body
    expected_signature = _compute_yookassa_signature(body)

    if not _constant_time_compare(signature, expected_signature):
        logger.warning(f"Webhook signature mismatch from {_get_client_ip(request)}")
        return HttpResponseForbidden("Invalid signature")

    # Step 4: Rate limiting
    ip = _get_client_ip(request)
    cache_key = f"webhook_rate_{ip}"
    if cache.get(cache_key, 0) >= 100:  # 100 requests per hour
        logger.warning(f"Rate limit exceeded for {ip}")
        return HttpResponse("Rate limit exceeded", status=429)
    cache.incr(cache_key, delta=1, timeout=3600)

    # Step 5: Process webhook atomically
    try:
        data = json.loads(body)
        event_id = data['id']
        event_data = data.get('event', {})
        event_type = event_data.get('type')
        payment_data = event_data.get('data', {})

        # Check for duplicate processing
        with transaction.atomic():
            payment_id = payment_data.get('id')
            payment = Payment.objects.select_for_update().get(
                yookassa_payment_id=payment_id
            )

            # Only process if still pending
            if payment.status != 'pending':
                logger.info(f"Payment {payment_id} already processed")
                return Response({'status': 'already_processed'})

            # Process based on event type
            if event_type == 'payment.succeeded':
                payment.status = 'succeeded'
                payment.raw_response = data
                payment.save()
                _handle_payment_success(payment)

            elif event_type == 'payment.canceled':
                payment.status = 'canceled'
                payment.raw_response = data
                payment.save()
                _handle_payment_canceled(payment)

            else:
                logger.warning(f"Unknown event type: {event_type}")
                # Still return 200 OK to prevent Yookassa retries

        return Response({'status': 'ok'})

    except Payment.DoesNotExist:
        logger.error(f"Payment not found: {payment_data.get('id')}")
        return Response({'error': 'payment_not_found'}, status=404)

    except json.JSONDecodeError:
        logger.error("Invalid JSON in webhook body")
        return HttpResponseBadRequest("Invalid JSON")

    except Exception as e:
        logger.exception(f"Unexpected webhook error: {e}")
        # Don't expose error details to client
        return Response({'error': 'internal_error'}, status=500)


def _compute_yookassa_signature(body: bytes) -> str:
    """Compute HMAC-SHA256 signature for webhook verification"""
    secret = settings.YOOKASSA_WEBHOOK_SECRET.encode()
    return hmac.new(secret, body, hashlib.sha256).hexdigest()


def _constant_time_compare(a: str, b: str) -> bool:
    """Constant-time comparison to prevent timing attacks"""
    return hmac.compare_digest(a, b)


def _get_client_ip(request):
    """Get client IP, considering proxy headers"""
    x_forwarded_for = request.META.get('HTTP_X_FORWARDED_FOR')
    if x_forwarded_for:
        # X-Forwarded-For can contain multiple IPs, take first
        ip = x_forwarded_for.split(',')[0].strip()
    else:
        ip = request.META.get('REMOTE_ADDR')
    return ip


def _verify_yookassa_ip(request) -> bool:
    """Verify request comes from Yookassa IP"""
    # Yookassa official IPs (check documentation)
    YOOKASSA_IPS = getattr(settings, 'YOOKASSA_WEBHOOK_IPS', [])

    ip = _get_client_ip(request)

    if not YOOKASSA_IPS:
        logger.warning("YOOKASSA_WEBHOOK_IPS not configured!")
        return False

    return ip in YOOKASSA_IPS
```

**Тест:**
```python
# backend/payments/tests/test_webhook_security.py
import json
import hmac
import hashlib
from django.test import TestCase, Client
from django.conf import settings
from django.utils import timezone
from payments.models import Payment
from rest_framework import status

class WebhookSecurityTest(TestCase):

    def setUp(self):
        self.client = Client()
        self.webhook_url = '/api/payments/webhook/yookassa/'

        self.payment = Payment.objects.create(
            yookassa_payment_id='test_payment_123',
            amount=1000.00,
            currency='RUB',
            status='pending'
        )

    def _create_signature(self, body: bytes) -> str:
        """Create valid webhook signature"""
        secret = settings.YOOKASSA_WEBHOOK_SECRET.encode()
        return hmac.new(secret, body, hashlib.sha256).hexdigest()

    def test_webhook_requires_signature(self):
        """Webhook without signature should be rejected"""
        payload = {
            'id': 'event_123',
            'event': {
                'type': 'payment.succeeded',
                'data': {'id': 'test_payment_123'}
            }
        }

        response = self.client.post(
            self.webhook_url,
            data=json.dumps(payload),
            content_type='application/json',
            HTTP_X_FORWARDED_FOR=settings.YOOKASSA_WEBHOOK_IPS[0] if settings.YOOKASSA_WEBHOOK_IPS else '1.1.1.1'
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_webhook_requires_valid_signature(self):
        """Webhook with invalid signature should be rejected"""
        payload = {
            'id': 'event_123',
            'event': {
                'type': 'payment.succeeded',
                'data': {'id': 'test_payment_123'}
            }
        }
        body = json.dumps(payload).encode()

        response = self.client.post(
            self.webhook_url,
            data=body,
            content_type='application/json',
            HTTP_WEBHOOK_SIGNATURE='invalid_signature_12345',
            HTTP_X_FORWARDED_FOR=settings.YOOKASSA_WEBHOOK_IPS[0] if settings.YOOKASSA_WEBHOOK_IPS else '1.1.1.1'
        )

        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_webhook_with_valid_signature_processes(self):
        """Webhook with valid signature should be processed"""
        payload = {
            'id': 'event_123',
            'event': {
                'type': 'payment.succeeded',
                'data': {'id': 'test_payment_123'}
            }
        }
        body = json.dumps(payload).encode()
        signature = self._create_signature(body)

        response = self.client.post(
            self.webhook_url,
            data=body,
            content_type='application/json',
            HTTP_WEBHOOK_SIGNATURE=signature,
            HTTP_X_FORWARDED_FOR=settings.YOOKASSA_WEBHOOK_IPS[0] if settings.YOOKASSA_WEBHOOK_IPS else '1.1.1.1'
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        # Verify payment was updated
        self.payment.refresh_from_db()
        self.assertEqual(self.payment.status, 'succeeded')

    def test_webhook_prevents_duplicate_processing(self):
        """Processing same webhook twice should be idempotent"""
        payload = {
            'id': 'event_123',
            'event': {
                'type': 'payment.succeeded',
                'data': {'id': 'test_payment_123'}
            }
        }
        body = json.dumps(payload).encode()
        signature = self._create_signature(body)

        # First request
        response1 = self.client.post(
            self.webhook_url,
            data=body,
            content_type='application/json',
            HTTP_WEBHOOK_SIGNATURE=signature,
            HTTP_X_FORWARDED_FOR=settings.YOOKASSA_WEBHOOK_IPS[0] if settings.YOOKASSA_WEBHOOK_IPS else '1.1.1.1'
        )
        self.assertEqual(response1.status_code, status.HTTP_200_OK)

        # Second request (duplicate)
        response2 = self.client.post(
            self.webhook_url,
            data=body,
            content_type='application/json',
            HTTP_WEBHOOK_SIGNATURE=signature,
            HTTP_X_FORWARDED_FOR=settings.YOOKASSA_WEBHOOK_IPS[0] if settings.YOOKASSA_WEBHOOK_IPS else '1.1.1.1'
        )
        self.assertEqual(response2.status_code, status.HTTP_200_OK)

        # Only one payment update should exist
        self.payment.refresh_from_db()
        self.assertEqual(self.payment.status, 'succeeded')
```

---

## H1: Fix N+1 Queries in Reports

### Файл: `backend/reports/services/generation_service.py`

**ДО:**
```python
# Line 27-100
def generate_student_progress(self, students: List[User], date_range: DateRange):
    """Generate progress report for students - INEFFICIENT"""

    reports = []
    for student in students:  # N iterations
        # Each of these queries runs N times = N+N+N+N
        assignments = AssignmentSubmission.objects.filter(student=student)
        materials = MaterialProgress.objects.filter(student=student)
        chat_count = ChatRoom.objects.filter(participants__user=student).count()
        lessons = Lesson.objects.filter(
            Q(student=student) | Q(teacher=student)
        )

        reports.append({
            'student': student,
            'assignments': assignments,
            'materials': materials,
            'chat_count': chat_count,
            'lessons': lessons,
        })

    return reports
```

**ПОСЛЕ:**
```python
from django.db.models import Count, Prefetch, Q
from django.db.models.functions import Coalesce

def generate_student_progress(self, students: List[User], date_range: DateRange):
    """Generate progress report for students - OPTIMIZED"""

    # Pre-fetch all needed data in 4 queries instead of N*4
    student_ids = [s.id for s in students]

    # Query 1: All submissions with related assignments
    submissions = AssignmentSubmission.objects.filter(
        student_id__in=student_ids
    ).select_related('assignment').prefetch_related('assignment__assigned_to')

    submission_prefetch = Prefetch(
        'assignmentsubmission_set',
        queryset=submissions
    )

    # Query 2: All material progress
    material_progress = MaterialProgress.objects.filter(
        student_id__in=student_ids
    ).select_related('material')

    progress_prefetch = Prefetch(
        'materialprogress_set',
        queryset=material_progress
    )

    # Query 3: Chat counts annotation
    chat_counts = ChatRoom.objects.filter(
        participants__user_id__in=student_ids
    ).values('participants__user_id').annotate(count=Count('id'))

    # Query 4: Lessons
    lessons = Lesson.objects.filter(
        Q(student_id__in=student_ids) | Q(teacher_id__in=student_ids)
    ).select_related('subject')

    # Execute all prefetches at once
    optimized_students = User.objects.filter(
        id__in=student_ids
    ).prefetch_related(
        submission_prefetch,
        progress_prefetch
    )

    # Build chat count dict
    chat_count_dict = {c['participants__user_id']: c['count'] for c in chat_counts}

    # Now build reports from prefetched data
    reports = []
    for student in optimized_students:
        lessons_for_student = [
            l for l in lessons if l.student_id == student.id or l.teacher_id == student.id
        ]

        reports.append({
            'student': student,
            'assignments': student.assignmentsubmission_set.all(),
            'materials': student.materialprogress_set.all(),
            'chat_count': chat_count_dict.get(student.id, 0),
            'lessons': lessons_for_student,
        })

    return reports
```

---

## Frontend: Fix Memory Leaks in WebSocket

### Файл: `frontend/src/pages/dashboard/Chat.tsx`

**ДО:**
```typescript
// Line 375-382
useEffect(() => {
  // WebSocket setup
  const ws = chatWebSocketService.connect(selectedChat?.id);

  return () => {
    ws?.disconnect();
  };
  // ПРОБЛЕМА: слишком много зависимостей
}, [
  selectedChat,
  user,
  handleWebSocketMessage,
  handleTyping,
  handleTypingStop,
  handleError
]);

// ПРОБЛЕМА: таймауты не очищаются при смене чата
const typingTimeoutsRef = useRef<Map<number, NodeJS.Timeout>>(new Map());
```

**ПОСЛЕ:**
```typescript
// Мемоизировать callback функции
const handleWebSocketMessage = useCallback((wsMessage: WSChatMessage) => {
  // ... логика обработки сообщения
  queryClient.setQueriesData(...)
}, [selectedChat?.id, queryClient]);  // ← только важные зависимости

const handleTyping = useCallback((userId: number) => {
  setTypingUsers((prev) => [...prev.filter(u => u.id !== userId), { id: userId }]);
}, []);

const handleTypingStop = useCallback((userId: number) => {
  setTypingUsers((prev) => prev.filter(u => u.id !== userId));
}, []);

// WebSocket effect с правильной очисткой
useEffect(() => {
  if (!selectedChat?.id) return;

  const ws = chatWebSocketService.connect(selectedChat.id);

  ws.on('message', handleWebSocketMessage);
  ws.on('typing', handleTyping);
  ws.on('typingStop', handleTypingStop);

  return () => {
    // Очистить ВСЕ таймауты для этого чата
    typingTimeoutsRef.current.forEach(timeout => clearTimeout(timeout));
    typingTimeoutsRef.current.clear();

    // Очистить switch timeout
    if (switchTimeoutRef.current) {
      clearTimeout(switchTimeoutRef.current);
      switchTimeoutRef.current = null;
    }

    // Отписать обработчики
    ws.off('message', handleWebSocketMessage);
    ws.off('typing', handleTyping);
    ws.off('typingStop', handleTypingStop);

    // Отключить WebSocket
    ws.disconnect();
  };
  // ← Минимальные зависимости
}, [selectedChat?.id, handleWebSocketMessage, handleTyping, handleTypingStop]);

// Отделить effect для инициализации
useEffect(() => {
  if (!user) return;

  chatWebSocketService.initialize(user.id);

  return () => {
    // Очистить при unmount компонента
  };
}, [user?.id]);
```

---

## Database Migration: Fix Lesson PROTECT → SET_NULL

### Файл: `backend/scheduling/migrations/0025_alter_lesson_cascades.py`

```python
from django.db import migrations, models
import django.db.models.deletion

class Migration(migrations.Migration):

    dependencies = [
        ('scheduling', '0024_previous_migration'),
        ('accounts', '0020_latest_accounts_migration'),
    ]

    operations = [
        # Change teacher FK from PROTECT to SET_NULL
        migrations.AlterField(
            model_name='lesson',
            name='teacher',
            field=models.ForeignKey(
                on_delete=django.db.models.deletion.SET_NULL,
                null=True,
                blank=True,
                related_name='taught_lessons',
                to='accounts.user'
            ),
        ),

        # Change student FK from PROTECT to SET_NULL
        migrations.AlterField(
            model_name='lesson',
            name='student',
            field=models.ForeignKey(
                null=True,
                blank=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name='student_lessons',
                to='accounts.user'
            ),
        ),
    ]
```

**Миграция данных:**
```python
# backend/scheduling/migrations/0026_backfill_lesson_nulls.py
from django.db import migrations

def cleanup_null_lessons(apps, schema_editor):
    """Clean up lessons with null teacher/student after SET_NULL"""
    Lesson = apps.get_model('scheduling', 'Lesson')

    # Find lessons with null teacher/student and CANCELLED status
    # These can be safely deleted as they represent cancelled lessons
    deleted_count, _ = Lesson.objects.filter(
        teacher__isnull=True,
        student__isnull=True,
        status='cancelled'
    ).delete()

    print(f"Cleaned up {deleted_count} orphaned lessons")

class Migration(migrations.Migration):

    dependencies = [
        ('scheduling', '0025_alter_lesson_cascades'),
    ]

    operations = [
        migrations.RunPython(cleanup_null_lessons, migrations.RunPython.noop),
    ]
```

---

## Summary of Changes

```
Total files to modify: 15-20
Total lines of code: ~500-600 (including tests)
Total time estimate: 50-60 hours for all 3 critical fixes
```

**По компонентам:**
- Accounts: 12-15 часов (token race + tests)
- Scheduling: 15-18 часов (lesson race + migrations + tests)
- Payments: 15-18 часов (webhook security + tests)
- Frontend: 8-10 часов (memory leak cleanup)

**Delivery timeline:**
- Week 1: Implement C1, C2, C3 (parallel)
- Week 2: Testing + security audit
- Week 2-3: Deploy to staging → load test
- Week 3: Deploy to production with monitoring
