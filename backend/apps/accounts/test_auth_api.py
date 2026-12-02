from django.conf import settings
from django.contrib.auth import get_user_model
from django.urls import reverse

from rest_framework import status
from rest_framework.test import APIClient, APITestCase


class AuthenticationAPITests(
    APITestCase
):
    def setUp(self):
        user_model = get_user_model()

        self.user = user_model.objects.create_user(
            username="dentista",
            email="dentista@test.local",
            password="TestPassword123!",
            first_name="Ana",
            last_name="Pérez",
            is_staff=False,
        )

        self.client = APIClient(
            enforce_csrf_checks=True
        )

    def _get_csrf_token(self):
        response = self.client.get(
            reverse(
                "accounts:auth-csrf"
            )
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertIn(
            settings.CSRF_COOKIE_NAME,
            self.client.cookies,
        )

        return response.data[
            "csrf_token"
        ]

    def _login(self):
        csrf_token = (
            self._get_csrf_token()
        )

        response = self.client.post(
            reverse(
                "accounts:auth-login"
            ),
            {
                "username": "dentista",
                "password": (
                    "TestPassword123!"
                ),
            },
            format="json",
            HTTP_X_CSRFTOKEN=csrf_token,
        )

        return response

    def test_csrf_endpoint_returns_token(
        self,
    ):
        csrf_token = (
            self._get_csrf_token()
        )

        self.assertTrue(
            csrf_token
        )

    def test_login_without_csrf_is_rejected(
        self,
    ):
        response = self.client.post(
            reverse(
                "accounts:auth-login"
            ),
            {
                "username": "dentista",
                "password": (
                    "TestPassword123!"
                ),
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_dentist_can_login_without_staff_permission(
        self,
    ):
        response = self._login()

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertFalse(
            response.data[
                "user"
            ][
                "is_staff"
            ]
        )

        self.assertEqual(
            response.data[
                "user"
            ][
                "username"
            ],
            "dentista",
        )

        self.assertIn(
            "csrf_token",
            response.data,
        )

    def test_invalid_credentials_are_rejected(
        self,
    ):
        csrf_token = (
            self._get_csrf_token()
        )

        response = self.client.post(
            reverse(
                "accounts:auth-login"
            ),
            {
                "username": "dentista",
                "password": (
                    "incorrect-password"
                ),
            },
            format="json",
            HTTP_X_CSRFTOKEN=csrf_token,
        )

        # Con autenticación basada en sesión,
        # DRF responde 403 cuando la autenticación
        # falla y no existe un esquema que entregue
        # WWW-Authenticate.
        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

        self.assertEqual(
            response.data["detail"],
            (
                "Usuario o contraseña incorrectos."
            ),
        )

    def test_authenticated_user_can_access_me(
        self,
    ):
        login_response = (
            self._login()
        )

        self.assertEqual(
            login_response.status_code,
            status.HTTP_200_OK,
        )

        response = self.client.get(
            reverse(
                "accounts:auth-me"
            )
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertEqual(
            response.data[
                "username"
            ],
            "dentista",
        )

        self.assertEqual(
            response.data[
                "first_name"
            ],
            "Ana",
        )

    def test_user_can_logout(
        self,
    ):
        login_response = (
            self._login()
        )

        self.assertEqual(
            login_response.status_code,
            status.HTTP_200_OK,
        )

        # Django rota el token CSRF al iniciar sesión,
        # por lo que utilizamos el nuevo token
        # retornado por el login.
        csrf_token = (
            login_response.data[
                "csrf_token"
            ]
        )

        logout_response = (
            self.client.post(
                reverse(
                    "accounts:auth-logout"
                ),
                {},
                format="json",
                HTTP_X_CSRFTOKEN=csrf_token,
            )
        )

        self.assertEqual(
            logout_response.status_code,
            status.HTTP_200_OK,
        )

        me_response = self.client.get(
            reverse(
                "accounts:auth-me"
            )
        )

        self.assertEqual(
            me_response.status_code,
            status.HTTP_403_FORBIDDEN,
        )