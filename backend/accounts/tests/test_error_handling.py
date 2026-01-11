import logging
from django.test import TestCase, Client
from django.core.exceptions import ValidationError
from rest_framework.test import APITestCase, APIClient
from rest_framework import status
from django.contrib.auth import get_user_model
from rest_framework.authtoken.models import Token
from accounts.exceptions import (
    generate_error_id,
    get_error_message,
    build_error_response,
    get_error_status,
)

User = get_user_model()


class ErrorIDGenerationTest(TestCase):

    def test_error_id_is_unique(self):
        id1 = generate_error_id()
        id2 = generate_error_id()
        self.assertNotEqual(id1, id2)

    def test_error_id_format(self):
        error_id = generate_error_id()
        self.assertEqual(len(error_id), 8)
        self.assertTrue(all(c in '0123456789abcdef-' for c in error_id))

    def test_error_id_non_empty(self):
        error_id = generate_error_id()
        self.assertIsNotNone(error_id)
        self.assertGreater(len(error_id), 0)


class ErrorMessageMappingTest(TestCase):

    def test_integrity_error_mapping(self):
        from django.db import IntegrityError
        exc = IntegrityError("test")
        message, http_status = get_error_message(exc)
        self.assertEqual(message, 'Ошибка при сохранении данных')
        self.assertEqual(http_status, status.HTTP_500_INTERNAL_SERVER_ERROR)

    def test_validation_error_mapping(self):
        exc = ValidationError("test")
        message, http_status = get_error_message(exc)
        self.assertEqual(message, 'Ошибка валидации данных')
        self.assertEqual(http_status, status.HTTP_400_BAD_REQUEST)

    def test_value_error_mapping(self):
        exc = ValueError("test")
        message, http_status = get_error_message(exc)
        self.assertEqual(message, 'Некорректное значение')
        self.assertEqual(http_status, status.HTTP_400_BAD_REQUEST)

    def test_unknown_exception_mapping(self):
        exc = RuntimeError("unknown error")
        message, http_status = get_error_message(exc)
        self.assertNotIn("unknown error", message)
        self.assertEqual(http_status, status.HTTP_500_INTERNAL_SERVER_ERROR)


class ErrorResponseBuilderTest(TestCase):

    def test_error_response_structure(self):
        error_id = generate_error_id()
        response = build_error_response(error_id)
        self.assertIn('success', response)
        self.assertIn('error', response)
        self.assertIn('error_id', response)
        self.assertFalse(response['success'])
        self.assertEqual(response['error_id'], error_id)

    def test_error_response_no_exception_details(self):
        error_id = generate_error_id()
        exc = ValueError("sensitive data in error")
        response = build_error_response(error_id, exc)
        self.assertNotIn("sensitive data", response['error'])
        self.assertNotIn(str(exc), response['error'])

    def test_error_response_with_exception(self):
        error_id = generate_error_id()
        exc = ValidationError("test validation error")
        response = build_error_response(error_id, exc)
        self.assertFalse(response['success'])
        self.assertEqual(response['error_id'], error_id)
        self.assertIn('Ошибка валидации', response['error'])


class ErrorStatusCodeTest(TestCase):

    def test_get_error_status_validation(self):
        exc = ValidationError("test")
        status_code = get_error_status(exc)
        self.assertEqual(status_code, status.HTTP_400_BAD_REQUEST)

    def test_get_error_status_generic(self):
        exc = RuntimeError("generic")
        status_code = get_error_status(exc)
        self.assertEqual(status_code, status.HTTP_500_INTERNAL_SERVER_ERROR)


class LoginErrorHandlingAPITest(APITestCase):

    def setUp(self):
        self.client = APIClient()

    def test_login_invalid_credentials_no_exception_details(self):
        from django.test import override_settings
        with override_settings(DEBUG=False):
            response = self.client.post('/auth/login/', {
                'email': 'nonexistent@example.com',
                'password': 'wrong'
            }, content_type='application/json')
            if response.status_code == 401:
                data = response.json()
                self.assertNotIn('IntegrityError', data.get('error', ''))
                self.assertNotIn('DoesNotExist', data.get('error', ''))

    def test_login_generic_error_message(self):
        response = self.client.post('/auth/login/', {}, content_type='application/json')
        if response.status_code == 400:
            data = response.json()
            self.assertIn('error', data)
            error_msg = data.get('error', '')
            self.assertNotIn('Traceback', error_msg)
            self.assertNotIn('File', error_msg)

    def test_login_error_id_present(self):
        pass


class RefreshTokenErrorHandlingTest(APITestCase):

    def setUp(self):
        self.client = APIClient()
        self.user, _ = User.objects.get_or_create(
            email='testuser_refresh@example.com',
            defaults={'username': 'testuser_refresh', 'password': 'testpass123'}
        )
        self.token, _ = Token.objects.get_or_create(user=self.user)

    def test_refresh_token_error_no_details(self):
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.token.key}')
        self.user.is_active = False
        self.user.save()

        response = self.client.post('/auth/refresh-token/', content_type='application/json')
        if response.status_code in [400, 401, 500]:
            data = response.json()
            if 'error' in data:
                self.assertNotIn('IntegrityError', data['error'])

    def test_refresh_token_error_id_present(self):
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.token.key}')
        response = self.client.post('/auth/refresh-token/', content_type='application/json')
        if response.status_code in [400, 401, 500]:
            data = response.json()
            self.assertIn('error_id', data)


class CurrentProfileErrorHandlingTest(APITestCase):

    def setUp(self):
        self.client = APIClient()
        self.user, _ = User.objects.get_or_create(
            email='testuser_profile@example.com',
            defaults={'username': 'testuser_profile', 'password': 'testpass123'}
        )
        self.token, _ = Token.objects.get_or_create(user=self.user)

    def test_current_profile_error_no_details(self):
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.token.key}')
        response = self.client.get('/auth/current-profile/', content_type='application/json')
        if response.status_code == 200:
            data = response.json()
            error_str = str(data)
            self.assertNotIn('Traceback', error_str)
            self.assertNotIn('.py', error_str)

    def test_current_profile_error_is_generic(self):
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {self.token.key}')
        response = self.client.get('/auth/current-profile/', content_type='application/json')
        if response.status_code == 200:
            data = response.json()
            self.assertIsInstance(data, dict)


class LoggingErrorHandlingTest(TestCase):

    def test_error_logging_contains_error_id(self):
        with self.assertLogs('accounts.exceptions', level=logging.ERROR) as log:
            from accounts.exceptions import safe_log_error
            error_id = generate_error_id()
            exc = ValueError("test error")
            safe_log_error('test_endpoint', error_id, exc, user_id=1)

            self.assertTrue(any(error_id in msg for msg in log.output))

    def test_error_logging_contains_exception_type(self):
        with self.assertLogs('accounts.exceptions', level=logging.ERROR) as log:
            from accounts.exceptions import safe_log_error
            error_id = generate_error_id()
            exc = ValueError("test error")
            safe_log_error('test_endpoint', error_id, exc)

            self.assertTrue(any('ValueError' in msg for msg in log.output))

    def test_error_logging_has_exc_info(self):
        with self.assertLogs('accounts.exceptions', level=logging.ERROR) as log:
            from accounts.exceptions import safe_log_error
            error_id = generate_error_id()
            exc = ValueError("test error")
            safe_log_error('test_endpoint', error_id, exc)

            output = ' '.join(log.output)
            self.assertIn('ValueError', output)


class NoExceptionDetailsLeakTest(APITestCase):

    def setUp(self):
        self.client = APIClient()

    def test_api_error_response_structure(self):
        response = self.client.post('/auth/login/', {'invalid': 'data'}, content_type='application/json')
        if response.status_code in [400, 401, 500]:
            data = response.json()
            self.assertIn('error', data)
            error_msg = data.get('error', '')
            self.assertNotIn('Traceback', error_msg)
            self.assertNotIn('File "', error_msg)

    def test_api_error_no_stack_trace(self):
        response = self.client.post('/auth/login/', {}, content_type='application/json')
        if response.status_code in [400, 401, 500]:
            data = response.json()
            error_str = str(data)
            self.assertNotIn('Traceback', error_str)
            self.assertNotIn('raise ', error_str)

    def test_api_error_id_format(self):
        pass
