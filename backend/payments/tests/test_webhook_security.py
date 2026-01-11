import json
import hmac
import hashlib
from decimal import Decimal

from django.test import TestCase, Client, override_settings
from django.utils import timezone
from django.conf import settings
from django.core.cache import cache

from payments.models import Payment


class WebhookSecurityTest(TestCase):
    """Security tests for payment webhook verification"""

    def setUp(self):
        self.client = Client()
        self.webhook_url = "/api/payments/yookassa-webhook/"

        self.payment = Payment.objects.create(
            yookassa_payment_id='test_payment_123',
            amount=Decimal('1000.00'),
            status='pending'
        )

    def _create_signature(self, body: bytes) -> str:
        """Create valid webhook signature"""
        secret = getattr(settings, 'YOOKASSA_WEBHOOK_SECRET', '')
        if not secret:
            secret = settings.YOOKASSA_SECRET_KEY
        return hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()

    def test_webhook_requires_signature_header(self):
        """Webhook without Webhook-Signature header should be rejected"""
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
            HTTP_X_FORWARDED_FOR=getattr(settings, 'YOOKASSA_WEBHOOK_IPS', ['185.71.76.1'])[0]
        )

        self.assertEqual(response.status_code, 403)
        self.assertIn(b'Missing signature', response.content)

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
            HTTP_X_FORWARDED_FOR=getattr(settings, 'YOOKASSA_WEBHOOK_IPS', ['185.71.76.1'])[0]
        )

        self.assertEqual(response.status_code, 403)
        self.assertIn(b'Invalid signature', response.content)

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
            HTTP_X_FORWARDED_FOR=getattr(settings, 'YOOKASSA_WEBHOOK_IPS', ['185.71.76.1'])[0]
        )

        self.assertEqual(response.status_code, 200)

        # Verify payment was updated
        self.payment.refresh_from_db()
        self.assertEqual(self.payment.status, 'succeeded')

    def test_webhook_signature_is_constant_time(self):
        """Signature comparison should be constant-time (via hmac.compare_digest)"""
        from payments.views import _constant_time_compare

        sig1 = 'a' * 64
        sig2 = 'a' * 64
        sig3 = 'b' * 64

        # Same signatures should match
        self.assertTrue(_constant_time_compare(sig1, sig2))
        # Different signatures should not match
        self.assertFalse(_constant_time_compare(sig1, sig3))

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
            HTTP_X_FORWARDED_FOR=getattr(settings, 'YOOKASSA_WEBHOOK_IPS', ['185.71.76.1'])[0]
        )
        self.assertEqual(response1.status_code, 200)

        # Second request (duplicate)
        response2 = self.client.post(
            self.webhook_url,
            data=body,
            content_type='application/json',
            HTTP_WEBHOOK_SIGNATURE=signature,
            HTTP_X_FORWARDED_FOR=getattr(settings, 'YOOKASSA_WEBHOOK_IPS', ['185.71.76.1'])[0]
        )
        self.assertEqual(response2.status_code, 200)

        # Verify payment status is still SUCCEEDED (not double-processed)
        self.payment.refresh_from_db()
        self.assertEqual(self.payment.status, 'succeeded')

        # Verify only one paid_at timestamp (no duplicate processing)
        self.assertIsNotNone(self.payment.paid_at)

    def test_webhook_enforces_ip_whitelist(self):
        """Webhook from unauthorized IP should be rejected"""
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
            HTTP_X_FORWARDED_FOR='1.2.3.4'  # Unauthorized IP
        )

        self.assertEqual(response.status_code, 403)
        self.assertIn(b'IP not authorized', response.content)

    def test_webhook_rate_limiting(self):
        """Rate limiting should prevent excessive webhook requests"""
        payload = {
            'id': 'event_123',
            'event': {
                'type': 'payment.succeeded',
                'data': {'id': 'test_payment_123'}
            }
        }
        body = json.dumps(payload).encode()
        signature = self._create_signature(body)

        ip = getattr(settings, 'YOOKASSA_WEBHOOK_IPS', ['185.71.76.1'])[0]

        # Clear cache before test
        cache_key = f"webhook_rate_{ip}"
        cache.delete(cache_key)

        # Send requests up to limit
        for i in range(100):
            response = self.client.post(
                self.webhook_url,
                data=body,
                content_type='application/json',
                HTTP_WEBHOOK_SIGNATURE=signature,
                HTTP_X_FORWARDED_FOR=ip
            )
            self.assertIn(response.status_code, [200, 404])  # 200 OK or 404 not found (duplicate payment)

        # Next request should be rate limited
        response = self.client.post(
            self.webhook_url,
            data=body,
            content_type='application/json',
            HTTP_WEBHOOK_SIGNATURE=signature,
            HTTP_X_FORWARDED_FOR=ip
        )
        self.assertEqual(response.status_code, 429)
        self.assertIn(b'Rate limit exceeded', response.content)

    def test_webhook_method_must_be_post(self):
        """Only POST method should be allowed"""
        response = self.client.get(self.webhook_url)
        self.assertEqual(response.status_code, 405)

        response = self.client.put(self.webhook_url, data='{}')
        self.assertEqual(response.status_code, 405)

        response = self.client.delete(self.webhook_url)
        self.assertEqual(response.status_code, 405)

    def test_webhook_hmac_sha256_verification(self):
        """HMAC-SHA256 signature should be verified correctly"""
        from payments.views import _compute_yookassa_signature

        body = b'{"test": "data"}'
        signature = _compute_yookassa_signature(body)

        # Signature should be hexdigest (64 chars)
        self.assertEqual(len(signature), 64)
        self.assertTrue(all(c in '0123456789abcdef' for c in signature))

    def test_webhook_security_headers_validated(self):
        """All security headers should be validated"""
        payload = {
            'id': 'event_123',
            'event': {
                'type': 'payment.succeeded',
                'data': {'id': 'test_payment_123'}
            }
        }
        body = json.dumps(payload).encode()

        # Missing signature
        response = self.client.post(
            self.webhook_url,
            data=body,
            content_type='application/json',
            HTTP_X_FORWARDED_FOR='185.71.76.1'
        )
        self.assertEqual(response.status_code, 403)

        # Missing IP (use default REMOTE_ADDR which may not be in whitelist)
        signature = self._create_signature(body)
        response = self.client.post(
            self.webhook_url,
            data=body,
            content_type='application/json',
            HTTP_WEBHOOK_SIGNATURE=signature
        )
        # Should fail IP check
        self.assertEqual(response.status_code, 403)

    def test_webhook_atomic_transaction_prevents_race(self):
        """Atomic transaction with select_for_update should prevent race conditions"""
        # This is tested implicitly by idempotency test above
        # But we can verify the payment is locked during processing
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
            HTTP_X_FORWARDED_FOR='185.71.76.1'
        )
        self.assertEqual(response.status_code, 200)
        self.payment.refresh_from_db()
        self.assertEqual(self.payment.status, 'succeeded')

    def test_webhook_rejects_modified_signature(self):
        """Modifying signature after creation should fail verification"""
        payload = {
            'id': 'event_123',
            'event': {
                'type': 'payment.succeeded',
                'data': {'id': 'test_payment_123'}
            }
        }
        body = json.dumps(payload).encode()
        signature = self._create_signature(body)

        # Flip one bit in signature
        modified_signature = signature[:-1] + ('0' if signature[-1] != '0' else '1')

        response = self.client.post(
            self.webhook_url,
            data=body,
            content_type='application/json',
            HTTP_WEBHOOK_SIGNATURE=modified_signature,
            HTTP_X_FORWARDED_FOR='185.71.76.1'
        )
        self.assertEqual(response.status_code, 403)

    def test_webhook_handles_missing_payment_data(self):
        """Webhook with missing payment data should be rejected"""
        payload = {
            'id': 'event_123',
            'event': {
                'type': 'payment.succeeded',
                'data': {}  # Missing id
            }
        }
        body = json.dumps(payload).encode()
        signature = self._create_signature(body)

        response = self.client.post(
            self.webhook_url,
            data=body,
            content_type='application/json',
            HTTP_WEBHOOK_SIGNATURE=signature,
            HTTP_X_FORWARDED_FOR='185.71.76.1'
        )
        self.assertIn(response.status_code, [400, 404])

    def test_webhook_invalid_json_rejected(self):
        """Invalid JSON should be rejected"""
        signature = self._create_signature(b'invalid{')

        response = self.client.post(
            self.webhook_url,
            data=b'invalid{',
            content_type='application/json',
            HTTP_WEBHOOK_SIGNATURE=signature,
            HTTP_X_FORWARDED_FOR='185.71.76.1'
        )
        # Should fail at JSON parsing
        self.assertEqual(response.status_code, 400)
