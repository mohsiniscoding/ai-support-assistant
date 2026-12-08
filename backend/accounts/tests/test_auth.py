import re
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.urls import get_resolver
from django.utils import timezone
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase

LOGIN = "/api/auth/login/"
LOGOUT = "/api/auth/logout/"
ME = "/api/auth/me/"
REGISTER = "/api/auth/register/"


class AuthTestCase(APITestCase):
    def setUp(self):
        cache.clear()  # login attempts are counted in the cache
        self.user = get_user_model().objects.create_user("agent", password="pass-123")

    def login(self, username="agent", password="pass-123"):
        return self.client.post(
            LOGIN, {"username": username, "password": password}, format="json"
        )

    def use_token(self, key):
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {key}")


class LoginTests(AuthTestCase):
    def test_returns_a_token_and_the_user(self):
        response = self.login()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["token"], Token.objects.get(user=self.user).key)
        self.assertEqual(response.data["user"]["username"], "agent")
        self.assertEqual(response.data["user"]["display_name"], "agent")

    def test_wrong_password_and_inactive_user_look_the_same(self):
        wrong_password = self.login(password="wrong")
        self.user.is_active = False
        self.user.save()
        inactive = self.login()
        self.assertEqual(wrong_password.status_code, 400)
        self.assertEqual(inactive.status_code, 400)
        self.assertEqual(wrong_password.data, inactive.data)
        self.assertFalse(Token.objects.exists())

    def test_missing_fields(self):
        response = self.client.post(LOGIN, {}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(set(response.data), {"username", "password"})

    def test_eleventh_attempt_in_a_minute_is_blocked(self):
        for _ in range(10):
            self.assertEqual(self.login(password="wrong").status_code, 400)
        self.assertEqual(self.login().status_code, 429)


class TokenTests(AuthTestCase):
    def test_me_returns_the_logged_in_user(self):
        self.use_token(self.login().data["token"])
        response = self.client.get(ME)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.data,
            {
                "id": self.user.id,
                "username": "agent",
                "first_name": "",
                "last_name": "",
                "display_name": "agent",
            },
        )

    def test_token_stops_working_after_logout(self):
        self.use_token(self.login().data["token"])
        self.assertEqual(self.client.post(LOGOUT).status_code, 204)
        self.assertEqual(self.client.get(ME).status_code, 401)

    def test_invalid_token(self):
        self.use_token("not-a-real-token")
        self.assertEqual(self.client.get(ME).status_code, 401)

    def test_deactivated_users_token_stops_working(self):
        self.use_token(self.login().data["token"])
        self.user.is_active = False
        self.user.save()
        self.assertEqual(self.client.get(ME).status_code, 401)


def api_paths(patterns, prefix="/"):
    """Yield every concrete /api/ path in the URL configuration."""
    for pattern in patterns:
        route = prefix + str(pattern.pattern)
        if hasattr(pattern, "url_patterns"):
            yield from api_paths(pattern.url_patterns, route)
        elif route.startswith("/api/"):
            # Routers add a .json style copy of each URL, served by the same view.
            if "drf_format_suffix" in route or "(?P<format>" in route:
                continue
            # Router URLs are regexes: (?P<pk>[^/.]+). path() URLs use <int:pk>.
            route = re.sub(r"\(\?P<\w+>[^)]*\)|<[^>]+>", "1", route)
            yield re.sub(r"[\^$\\?]", "", route)


class EveryEndpointNeedsATokenTests(APITestCase):
    def test_only_login_and_register_are_open(self):
        paths = set(api_paths(get_resolver().url_patterns))
        self.assertTrue({LOGIN, LOGOUT, ME} <= paths)
        for path in paths - {LOGIN, REGISTER}:
            for method in ["get", "post", "put", "patch", "delete"]:
                with self.subTest(path=path, method=method):
                    response = getattr(self.client, method)(path)
                    self.assertEqual(response.status_code, 401)


class TokenExpiryTests(AuthTestCase):
    def age_token(self, key, days):
        Token.objects.filter(key=key).update(
            created=timezone.now() - timedelta(days=days)
        )

    def test_token_works_until_it_expires(self):
        key = self.login().data["token"]
        self.age_token(key, 6)
        self.use_token(key)
        self.assertEqual(self.client.get(ME).status_code, 200)

    def test_expired_token_is_rejected_and_deleted(self):
        key = self.login().data["token"]
        self.age_token(key, 8)
        self.use_token(key)
        response = self.client.get(ME)
        self.assertEqual(response.status_code, 401)
        self.assertEqual(response.data["detail"], "Your session expired. Log in again.")
        self.assertFalse(Token.objects.filter(key=key).exists())

    def test_logging_in_again_replaces_an_expired_token(self):
        old = self.login().data["token"]
        self.age_token(old, 8)
        new = self.login().data["token"]
        self.assertNotEqual(old, new)
        self.use_token(new)
        self.assertEqual(self.client.get(ME).status_code, 200)


class RegisterTests(AuthTestCase):
    def register(self, **overrides):
        data = {
            "first_name": "Mohsin",
            "last_name": "Raza",
            "username": "mohsin",
            "password": "blue-river-42",
            **overrides,
        }
        return self.client.post(REGISTER, data, format="json")

    def test_creates_the_agent_and_logs_them_in(self):
        response = self.register()
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.data["user"]["display_name"], "Mohsin Raza")
        self.use_token(response.data["token"])
        self.assertEqual(self.client.get(ME).data["username"], "mohsin")

    def test_username_is_unique_ignoring_case(self):
        response = self.register(username="AGENT")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["username"], ["This username is taken."])

    def test_weak_passwords_are_rejected(self):
        for password in ["short1", "password123", "12345678901", "mohsinraza1"]:
            with self.subTest(password=password):
                response = self.register(password=password)
                self.assertEqual(response.status_code, 400)
                self.assertIn("password", response.data)
        self.assertFalse(Token.objects.exists())

    def test_names_and_fields_are_required(self):
        response = self.client.post(REGISTER, {}, format="json")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(
            set(response.data), {"first_name", "last_name", "username", "password"}
        )

    def test_sixth_sign_up_in_a_minute_is_blocked(self):
        for n in range(5):
            self.register(username=f"agent-{n}")
        self.assertEqual(self.register(username="agent-6").status_code, 429)
