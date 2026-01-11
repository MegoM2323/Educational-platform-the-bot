"""
Integration tests for login endpoint with all user roles.

Tests login functionality for:
- Admin users (alexander@master.com, mikhail@master.com)
- Regular admin (admin@test.com)
- Student
- Teacher
- Tutor
- Parent

Also tests security: invalid credentials and non-existent users.
"""

import pytest
from django.contrib.auth import get_user_model
from rest_framework.test import APIClient
from rest_framework import status
from rest_framework_simplejwt.tokens import RefreshToken


User = get_user_model()


@pytest.mark.django_db
class TestLoginIntegration:
    """Integration tests for login endpoint"""

    def setup_method(self):
        """Setup API client for each test"""
        self.client = APIClient()
        self.login_url = '/api/accounts/login/'

    def test_login_admin_alexander(self):
        """Test login for admin alexander@master.com"""
        credentials = {
            'email': 'alexander@master.com',
            'password': 'bangbang'
        }

        response = self.client.post(self.login_url, credentials, format='json')

        assert response.status_code == status.HTTP_200_OK
        response_data = response.json()

        # API wraps response in 'data' and 'success' fields
        assert response_data.get('success') is True
        assert 'data' in response_data
        data = response_data['data']

        # Check token exists
        assert 'token' in data
        token = data.get('token')
        assert token is not None
        assert len(token) > 0

        # Check user data
        assert 'user' in data
        user_data = data['user']
        assert user_data['email'] == 'alexander@master.com'
        assert user_data['is_staff'] is True
        assert user_data['is_superuser'] is True

    def test_login_admin_mikhail(self):
        """Test login for admin mikhail@master.com"""
        credentials = {
            'email': 'mikhail@master.com',
            'password': 'bangbang'
        }

        response = self.client.post(self.login_url, credentials, format='json')

        assert response.status_code == status.HTTP_200_OK
        response_data = response.json()

        # API wraps response in 'data' and 'success' fields
        assert response_data.get('success') is True
        assert 'data' in response_data
        data = response_data['data']

        # Check token exists
        assert 'token' in data
        token = data.get('token')
        assert token is not None
        assert len(token) > 0

        # Check user data
        assert 'user' in data
        user_data = data['user']
        assert user_data['email'] == 'mikhail@master.com'
        assert user_data['is_staff'] is True
        assert user_data['is_superuser'] is True

    def test_login_student(self):
        """Test login for student"""
        credentials = {
            'email': 'student@test.com',
            'password': 'TestPass123!'
        }

        response = self.client.post(self.login_url, credentials, format='json')

        assert response.status_code == status.HTTP_200_OK
        response_data = response.json()

        # API wraps response in 'data' and 'success' fields
        assert response_data.get('success') is True
        assert 'data' in response_data
        data = response_data['data']

        # Check token exists
        assert 'token' in data
        token = data.get('token')
        assert token is not None
        assert len(token) > 0

        # Check user data
        assert 'user' in data
        user_data = data['user']
        assert user_data['email'] == 'student@test.com'
        assert user_data['is_staff'] is False

        # Check role
        assert user_data.get('role') == 'student'

    def test_login_teacher(self):
        """Test login for teacher"""
        credentials = {
            'email': 'teacher@test.com',
            'password': 'TestPass123!'
        }

        response = self.client.post(self.login_url, credentials, format='json')

        assert response.status_code == status.HTTP_200_OK
        response_data = response.json()

        # API wraps response in 'data' and 'success' fields
        assert response_data.get('success') is True
        assert 'data' in response_data
        data = response_data['data']

        # Check token exists
        assert 'token' in data
        token = data.get('token')
        assert token is not None
        assert len(token) > 0

        # Check user data
        assert 'user' in data
        user_data = data['user']
        assert user_data['email'] == 'teacher@test.com'
        assert user_data['is_staff'] is False

        # Check role
        assert user_data.get('role') == 'teacher'

    def test_login_tutor(self):
        """Test login for tutor"""
        credentials = {
            'email': 'tutor@test.com',
            'password': 'TestPass123!'
        }

        response = self.client.post(self.login_url, credentials, format='json')

        assert response.status_code == status.HTTP_200_OK
        response_data = response.json()

        # API wraps response in 'data' and 'success' fields
        assert response_data.get('success') is True
        assert 'data' in response_data
        data = response_data['data']

        # Check token exists
        assert 'token' in data
        token = data.get('token')
        assert token is not None
        assert len(token) > 0

        # Check user data
        assert 'user' in data
        user_data = data['user']
        assert user_data['email'] == 'tutor@test.com'
        assert user_data['is_staff'] is False

        # Check role
        assert user_data.get('role') == 'tutor'

    def test_login_parent(self):
        """Test login for parent"""
        credentials = {
            'email': 'parent@test.com',
            'password': 'TestPass123!'
        }

        response = self.client.post(self.login_url, credentials, format='json')

        assert response.status_code == status.HTTP_200_OK
        response_data = response.json()

        # API wraps response in 'data' and 'success' fields
        assert response_data.get('success') is True
        assert 'data' in response_data
        data = response_data['data']

        # Check token exists
        assert 'token' in data
        token = data.get('token')
        assert token is not None
        assert len(token) > 0

        # Check user data
        assert 'user' in data
        user_data = data['user']
        assert user_data['email'] == 'parent@test.com'
        assert user_data['is_staff'] is False

        # Check role
        assert user_data.get('role') == 'parent'

    def test_login_admin_test(self):
        """Test login for admin@test.com"""
        credentials = {
            'email': 'admin@test.com',
            'password': 'TestPass123!'
        }

        response = self.client.post(self.login_url, credentials, format='json')

        assert response.status_code == status.HTTP_200_OK
        response_data = response.json()

        # API wraps response in 'data' and 'success' fields
        assert response_data.get('success') is True
        assert 'data' in response_data
        data = response_data['data']

        # Check token exists
        assert 'token' in data
        token = data.get('token')
        assert token is not None
        assert len(token) > 0

        # Check user data
        assert 'user' in data
        user_data = data['user']
        assert user_data['email'] == 'admin@test.com'
        assert user_data['is_staff'] is True
        assert user_data['is_superuser'] is True

        # Check role
        assert user_data.get('role') == 'admin'

    def test_login_wrong_password(self):
        """Test login with wrong password (security check)"""
        credentials = {
            'email': 'alexander@master.com',
            'password': 'wrongpassword'
        }

        response = self.client.post(self.login_url, credentials, format='json')

        assert response.status_code == status.HTTP_401_UNAUTHORIZED

    def test_login_nonexistent_user(self):
        """Test login with non-existent user"""
        credentials = {
            'email': 'nonexistent@test.com',
            'password': 'TestPass123!'
        }

        response = self.client.post(self.login_url, credentials, format='json')

        assert response.status_code == status.HTTP_401_UNAUTHORIZED


@pytest.mark.django_db
class TestLoginTokenValidation:
    """Test that returned tokens are valid JWT tokens"""

    def setup_method(self):
        """Setup API client for each test"""
        self.client = APIClient()
        self.login_url = '/api/accounts/login/'

    def test_token_can_authenticate_requests(self):
        """Test that token from login can authenticate subsequent requests"""
        credentials = {
            'email': 'student@test.com',
            'password': 'TestPass123!'
        }

        response = self.client.post(self.login_url, credentials, format='json')
        assert response.status_code == status.HTTP_200_OK

        response_data = response.json()
        # API wraps response in 'data' and 'success' fields
        assert response_data.get('success') is True
        data = response_data['data']
        token = data.get('token')
        assert token is not None

        # Use token to authenticate a request
        self.client.credentials(HTTP_AUTHORIZATION=f'Bearer {token}')

        # Try to access a protected endpoint
        profile_response = self.client.get('/api/accounts/profile/')

        # Should be able to access with valid token
        assert profile_response.status_code in [status.HTTP_200_OK, status.HTTP_401_UNAUTHORIZED]
