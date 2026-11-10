from datetime import timedelta

import pytest
from django.conf import settings
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.passwords import ALPHABET, DIGITS, LOWER, UPPER, generate_temp_password
from apps.accounts.services import reset_password
from apps.accounts.tests.factories import DEFAULT_PASSWORD, UserFactory
from apps.audit.models import AuditLog

pytestmark = pytest.mark.django_db

LOGIN = "/api/v1/auth/login/"
REFRESH = "/api/v1/auth/refresh/"
LOGOUT = "/api/v1/auth/logout/"
ME = "/api/v1/auth/me/"
CHANGE = "/api/v1/auth/change-password/"
COOKIE = settings.REFRESH_COOKIE_NAME
AJAX = {"HTTP_X_REQUESTED_WITH": "XMLHttpRequest"}


def login(client, username, password=DEFAULT_PASSWORD, ip="10.0.0.1"):
    return client.post(LOGIN, {"username": username, "password": password}, format="json", REMOTE_ADDR=ip)


def bearer(client, access):
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
    return client


class TestLogin:
    def test_success_returns_access_user_and_httponly_cookie(self, api_client, shop_admin):
        response = login(api_client, shop_admin.username)
        assert response.status_code == 200
        body = response.json()
        assert set(body) == {"access", "user"}
        assert "refresh" not in body
        assert body["user"]["username"] == shop_admin.username
        assert body["user"]["role"] == "SHOP_ADMIN"
        assert body["user"]["shop_id"] == str(shop_admin.shop_id)
        assert body["user"]["shop_name"] == shop_admin.shop.name
        assert body["user"]["must_change_password"] is False

        cookie = response.cookies[COOKIE]
        assert cookie["httponly"]
        assert cookie["path"] == "/api/v1/auth/"
        assert cookie["samesite"] == "Strict"

    def test_username_is_case_insensitive(self, api_client, shop_admin):
        assert login(api_client, shop_admin.username.upper()).status_code == 200

    @pytest.mark.parametrize("username", ["nobody", None])
    def test_wrong_credentials_same_error(self, api_client, shop_admin, username):
        response = login(api_client, username or shop_admin.username, "wrong-password")
        assert response.status_code == 400
        assert response.json()["code"] == "invalid_credentials"
        assert COOKIE not in response.cookies

    def test_inactive_user_cannot_login(self, api_client, shop_admin):
        shop_admin.is_active = False
        shop_admin.save()
        assert login(api_client, shop_admin.username).json()["code"] == "invalid_credentials"

    def test_missing_fields(self, api_client):
        response = api_client.post(LOGIN, {}, format="json")
        assert response.status_code == 400
        assert set(response.json()["fields"]) == {"username", "password"}


class TestLockout:
    def test_locks_after_five_failures_for_same_ip(self, api_client, shop_admin):
        for _ in range(5):
            assert login(api_client, shop_admin.username, "bad").status_code == 400
        response = login(api_client, shop_admin.username)  # correct password, still locked
        assert response.status_code == 423
        assert response.json()["code"] == "account_locked"
        assert AuditLog.objects.filter(action="auth.lockout").count() == 1

    def test_other_ip_is_not_locked(self, api_client, shop_admin):
        for _ in range(5):
            login(api_client, shop_admin.username, "bad", ip="6.6.6.6")
        assert login(api_client, shop_admin.username, ip="6.6.6.6").status_code == 423
        assert login(api_client, shop_admin.username, ip="10.0.0.9").status_code == 200

    def test_success_resets_failure_counter(self, api_client, shop_admin):
        for _ in range(4):
            login(api_client, shop_admin.username, "bad")
        assert login(api_client, shop_admin.username).status_code == 200
        for _ in range(4):
            login(api_client, shop_admin.username, "bad")
        assert login(api_client, shop_admin.username).status_code == 200

    def test_lock_expires(self, api_client, shop_admin, settings):
        settings.LOGIN_LOCKOUT_SECONDS = 1
        for _ in range(5):
            login(api_client, shop_admin.username, "bad")
        assert login(api_client, shop_admin.username).status_code == 423
        import time

        time.sleep(1.1)
        assert login(api_client, shop_admin.username).status_code == 200

    def test_password_reset_clears_lockout(self, api_client, shop_admin, super_admin):
        for _ in range(5):
            login(api_client, shop_admin.username, "bad")
        temp = reset_password(shop_admin, super_admin)
        assert login(api_client, shop_admin.username, temp).status_code == 200


def test_login_is_throttled_per_ip(api_client, shop_admin):
    for i in range(20):
        login(api_client, f"ghost{i}", "bad", ip="7.7.7.7")
    response = login(api_client, shop_admin.username, ip="7.7.7.7")
    assert response.status_code == 429
    assert response.json()["code"] == "throttled"


class TestRefresh:
    def test_requires_ajax_header(self, api_client, shop_admin):
        login(api_client, shop_admin.username)
        response = api_client.post(REFRESH)
        assert response.status_code == 403

    def test_without_cookie_is_401(self, api_client):
        response = api_client.post(REFRESH, **AJAX)
        assert response.status_code == 401
        assert response.json()["code"] == "token_not_valid"

    def test_rotates_and_blacklists_old_cookie(self, api_client, shop_admin):
        login(api_client, shop_admin.username)
        old_cookie = api_client.cookies[COOKIE].value

        response = api_client.post(REFRESH, **AJAX)
        assert response.status_code == 200
        assert set(response.json()) == {"access"}
        new_cookie = response.cookies[COOKIE].value
        assert new_cookie != old_cookie
        assert bearer(APIClient(), response.json()["access"]).get(ME).status_code == 200

        replay = APIClient()
        replay.cookies[COOKIE] = old_cookie
        assert replay.post(REFRESH, **AJAX).status_code == 401

    def test_token_version_bump_kills_refresh(self, api_client, shop_admin):
        login(api_client, shop_admin.username)
        shop_admin.bump_token_version()
        response = api_client.post(REFRESH, **AJAX)
        assert response.status_code == 401
        assert response.cookies[COOKIE].value == ""

    def test_inactive_user_cannot_refresh(self, api_client, shop_admin):
        login(api_client, shop_admin.username)
        shop_admin.is_active = False
        shop_admin.save()
        assert api_client.post(REFRESH, **AJAX).status_code == 401

    def test_garbage_cookie(self, api_client):
        api_client.cookies[COOKIE] = "garbage"
        assert api_client.post(REFRESH, **AJAX).status_code == 401


class TestLogout:
    def test_blacklists_refresh_and_clears_cookie(self, api_client, shop_admin):
        login(api_client, shop_admin.username)
        cookie = api_client.cookies[COOKIE].value
        response = api_client.post(LOGOUT, **AJAX)
        assert response.status_code == 204
        assert response.cookies[COOKIE].value == ""

        replay = APIClient()
        replay.cookies[COOKIE] = cookie
        assert replay.post(REFRESH, **AJAX).status_code == 401

    def test_logout_without_cookie_is_ok(self, api_client):
        assert api_client.post(LOGOUT, **AJAX).status_code == 204

    def test_requires_ajax_header(self, api_client):
        assert api_client.post(LOGOUT).status_code == 403


class TestMe:
    def test_returns_profile(self, auth_client, shop_admin):
        body = auth_client(shop_admin).get(ME).json()
        assert body["id"] == str(shop_admin.id)
        assert body["shop_is_active"] is True
        assert body["subscription_expired"] is False
        assert body["subscription_read_only"] is False

    def test_super_admin_has_no_shop(self, auth_client, super_admin):
        body = auth_client(super_admin).get(ME).json()
        assert body["shop_id"] is None
        assert body["shop_name"] is None
        assert body["role"] == "SUPER_ADMIN"

    def test_available_with_pending_password_change(self, auth_client, shop_admin):
        shop_admin.must_change_password = True
        shop_admin.save()
        response = auth_client(shop_admin).get(ME)
        assert response.status_code == 200
        assert response.json()["must_change_password"] is True

    def test_available_when_shop_blocked(self, auth_client, shop_admin):
        shop_admin.shop.is_active = False
        shop_admin.shop.save()
        response = auth_client(shop_admin).get(ME)
        assert response.status_code == 200
        assert response.json()["shop_is_active"] is False

    def test_subscription_flags(self, auth_client, shop_admin, agent):
        shop_admin.shop.plan_expires_at = timezone.now() - timedelta(days=1)
        shop_admin.shop.save()
        admin_body = auth_client(shop_admin).get(ME).json()
        agent_body = auth_client(agent).get(ME).json()
        assert admin_body["subscription_expired"] and admin_body["subscription_read_only"]
        assert agent_body["subscription_expired"] and not agent_body["subscription_read_only"]

    def test_unauthenticated(self, api_client):
        assert api_client.get(ME).status_code == 401


class TestChangePassword:
    NEW = "Yangi-parol-2026"

    @pytest.fixture
    def pending_admin(self, shop):
        return UserFactory(shop=shop, must_change_password=True)

    def test_flow_from_temporary_password(self, api_client, pending_admin):
        access = login(api_client, pending_admin.username).json()["access"]
        bearer(api_client, access)
        old_cookie = api_client.cookies[COOKIE].value

        blocked = api_client.get("/api/v1/health/")  # public, still fine
        assert blocked.status_code == 200

        response = api_client.post(
            CHANGE, {"old_password": DEFAULT_PASSWORD, "new_password": self.NEW}, format="json"
        )
        assert response.status_code == 200
        new_access = response.json()["access"]
        assert response.cookies[COOKIE].value not in ("", old_cookie)

        pending_admin.refresh_from_db()
        assert pending_admin.must_change_password is False
        assert pending_admin.check_password(self.NEW)

        # old access token is revoked, new one works
        assert api_client.get(ME).status_code == 401
        assert bearer(APIClient(), new_access).get(ME).status_code == 200
        # old refresh cookie (other sessions) is dead
        replay = APIClient()
        replay.cookies[COOKIE] = old_cookie
        assert replay.post(REFRESH, **AJAX).status_code == 401
        assert AuditLog.objects.filter(
            action="auth.password_changed", object_id=str(pending_admin.id)
        ).exists()

    def test_wrong_old_password(self, auth_client, shop_admin):
        response = auth_client(shop_admin).post(
            CHANGE, {"old_password": "nope", "new_password": self.NEW}, format="json"
        )
        assert response.status_code == 400
        assert list(response.json()["fields"]) == ["old_password"]

    @pytest.mark.parametrize("new", ["short", "12345678901", "password123"])
    def test_weak_new_password(self, auth_client, shop_admin, new):
        response = auth_client(shop_admin).post(
            CHANGE, {"old_password": DEFAULT_PASSWORD, "new_password": new}, format="json"
        )
        assert response.status_code == 400
        assert list(response.json()["fields"]) == ["new_password"]

    def test_same_password_rejected(self, auth_client, shop_admin):
        response = auth_client(shop_admin).post(
            CHANGE, {"old_password": DEFAULT_PASSWORD, "new_password": DEFAULT_PASSWORD}, format="json"
        )
        assert response.json()["fields"]["new_password"]


def test_temp_password_shape():
    for _ in range(200):
        password = generate_temp_password()
        assert len(password) == 12
        assert set(password) <= set(ALPHABET)
        assert any(c in UPPER for c in password)
        assert any(c in LOWER for c in password)
        assert any(c in DIGITS for c in password)
    assert len({generate_temp_password() for _ in range(100)}) == 100
