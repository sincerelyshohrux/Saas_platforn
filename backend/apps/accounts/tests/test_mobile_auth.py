import uuid
from datetime import timedelta

import pytest
import time_machine
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import MobileDevice
from apps.accounts.services import reset_password
from apps.accounts.tests.factories import DEFAULT_PASSWORD, AgentFactory, SuperAdminFactory, UserFactory
from apps.audit.models import AuditLog
from apps.core.roles import Role

pytestmark = pytest.mark.django_db

WEB_LOGIN = "/api/v1/auth/login/"
CHANGE_PASSWORD = "/api/v1/auth/change-password/"
LOGIN = "/api/v1/auth/mobile/login/"
REFRESH = "/api/v1/auth/mobile/refresh/"
LOGOUT = "/api/v1/auth/mobile/logout/"
ME = "/api/v1/auth/me/"
DEVICES = "/api/v1/auth/devices/"
VERSION = "/api/v1/app/version/"


def mobile_login(client, user, device_id=None, password=DEFAULT_PASSWORD, **extra):
    payload = {
        "username": user.username,
        "password": password,
        "device_id": str(device_id or uuid.uuid4()),
        "device_name": "Pixel 8",
        "platform": "android",
        "app_version": "1.0.0",
        **extra,
    }
    return client.post(LOGIN, payload, format="json", REMOTE_ADDR="10.0.0.9")


def refresh(client, token):
    return client.post(REFRESH, {"refresh": token}, format="json")


def me(token):
    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
    return client.get(ME)


@pytest.fixture
def agent():
    return AgentFactory()


class TestSamePasswordAsWeb:
    """One account, one password: whatever opens the website opens the app."""

    @pytest.mark.parametrize("role", [Role.SHOP_ADMIN, Role.AGENT, Role.DRIVER])
    def test_web_password_opens_the_app(self, api_client, role):
        user = UserFactory(role=role)
        web = api_client.post(
            WEB_LOGIN, {"username": user.username, "password": DEFAULT_PASSWORD}, format="json"
        )
        assert web.status_code == 200
        response = mobile_login(APIClient(), user)
        assert response.status_code == 200
        assert response.json()["user"]["role"] == role

    def test_password_changed_on_web_applies_to_the_app(self, api_client, agent):
        tokens = mobile_login(api_client, agent).json()
        web = APIClient()
        web.force_authenticate(agent)
        new_password = "Yangi-parol-2026!"
        changed = web.post(
            CHANGE_PASSWORD,
            {"old_password": DEFAULT_PASSWORD, "new_password": new_password},
            format="json",
        )
        assert changed.status_code == 200
        assert me(tokens["access"]).status_code == 401
        assert mobile_login(APIClient(), agent).status_code == 400
        assert mobile_login(APIClient(), agent, password=new_password).status_code == 200


class TestMobileLogin:
    def test_returns_both_tokens_in_json_and_no_cookie(self, api_client, agent):
        response = mobile_login(api_client, agent)
        assert response.status_code == 200
        body = response.json()
        assert set(body) == {"access", "refresh", "user"}
        assert body["user"]["role"] == Role.AGENT
        assert not response.cookies
        assert me(body["access"]).status_code == 200

    def test_creates_device_and_audit(self, api_client, agent):
        device_id = uuid.uuid4()
        mobile_login(api_client, agent, device_id)
        device = MobileDevice.objects.get(user=agent)
        assert device.device_id == device_id
        assert device.platform == "android"
        assert device.is_active
        assert AuditLog.objects.filter(action="auth.mobile_login").count() == 1

    def test_wrong_password_uses_web_error_and_lockout(self, api_client, agent):
        for _ in range(5):
            assert mobile_login(api_client, agent, password="bad").json()["code"] == "invalid_credentials"
        response = mobile_login(api_client, agent)
        assert response.status_code == 423
        assert response.json()["code"] == "account_locked"

    @pytest.mark.parametrize("make_user", [lambda: UserFactory(role=Role.CUSTOMER), SuperAdminFactory])
    def test_web_only_roles_cannot_use_the_app(self, api_client, make_user):
        user = make_user()
        response = mobile_login(api_client, user)
        assert response.status_code == 403
        assert response.json()["code"] == "mobile_role_not_allowed"
        assert not MobileDevice.objects.exists()

    def test_validates_platform_and_version(self, api_client, agent):
        response = mobile_login(api_client, agent, platform="windows", app_version="latest")
        assert response.status_code == 400
        assert set(response.json()["fields"]) == {"platform", "app_version"}

    def test_relogin_on_same_install_ends_the_old_token_family(self, api_client, agent):
        device_id = uuid.uuid4()
        first = mobile_login(api_client, agent, device_id).json()
        second = mobile_login(api_client, agent, device_id).json()
        assert MobileDevice.objects.filter(user=agent).count() == 1
        assert me(first["access"]).status_code == 401
        assert refresh(api_client, first["refresh"]).status_code == 401
        assert me(second["access"]).status_code == 200


class TestMobileRefresh:
    def test_rotates_the_pair(self, api_client, agent):
        tokens = mobile_login(api_client, agent).json()
        response = refresh(api_client, tokens["refresh"])
        assert response.status_code == 200
        new = response.json()
        assert set(new) == {"access", "refresh"}
        assert new["refresh"] != tokens["refresh"]
        assert me(new["access"]).status_code == 200

    def test_reusing_a_rotated_token_revokes_the_device(self, api_client, agent):
        tokens = mobile_login(api_client, agent).json()
        new = refresh(api_client, tokens["refresh"]).json()

        replay = refresh(api_client, tokens["refresh"])  # attacker (or bug) replays the old token
        assert replay.status_code == 401
        assert replay.json()["code"] == "token_not_valid"

        device = MobileDevice.objects.get(user=agent)
        assert device.revoked_at is not None
        assert device.revoke_reason == "reuse"
        assert AuditLog.objects.filter(action="auth.mobile_refresh_reuse").count() == 1
        # The legitimate holder of the newest pair is signed out too.
        assert me(new["access"]).status_code == 401
        assert refresh(api_client, new["refresh"]).status_code == 401

    def test_other_devices_survive_a_reuse_on_one_device(self, api_client, agent):
        phone = mobile_login(api_client, agent).json()
        tablet = mobile_login(api_client, agent).json()
        refresh(api_client, phone["refresh"])
        refresh(api_client, phone["refresh"])
        assert me(tablet["access"]).status_code == 200

    def test_web_refresh_token_is_rejected(self, api_client, agent):
        from apps.accounts.tokens import issue_tokens

        _, web_refresh = issue_tokens(agent)
        assert refresh(api_client, web_refresh).status_code == 401

    def test_garbage_token(self, api_client):
        assert refresh(api_client, "not-a-jwt").status_code == 401

    def test_idle_device_must_sign_in_again(self, api_client, agent):
        tokens = mobile_login(api_client, agent).json()
        with time_machine.travel(timezone.now() + timedelta(days=15), tick=False):
            assert refresh(api_client, tokens["refresh"]).status_code == 401

    def test_active_device_keeps_working_past_the_web_lifetime(self, api_client, agent):
        tokens = mobile_login(api_client, agent).json()
        start = timezone.now()
        for days in (6, 12, 18):  # beyond the 7-day web refresh lifetime, never idle 14 days
            with time_machine.travel(start + timedelta(days=days), tick=False):
                response = refresh(api_client, tokens["refresh"])
                assert response.status_code == 200
                tokens = response.json()

    def test_password_reset_ends_mobile_sessions(self, api_client, agent):
        tokens = mobile_login(api_client, agent).json()
        reset_password(agent, actor=UserFactory(shop=agent.shop))
        assert me(tokens["access"]).status_code == 401
        assert refresh(api_client, tokens["refresh"]).status_code == 401

    def test_deactivated_user(self, api_client, agent):
        tokens = mobile_login(api_client, agent).json()
        agent.is_active = False
        agent.save()
        assert refresh(api_client, tokens["refresh"]).status_code == 401


class TestWebRefreshRefusesMobileTokens:
    def test_revoked_device_token_cannot_become_a_web_session(self, api_client, agent):
        from django.conf import settings

        tokens = mobile_login(api_client, agent).json()
        assert api_client.post(LOGOUT, {"refresh": tokens["refresh"]}, format="json").status_code == 204
        web = APIClient()
        web.cookies[settings.REFRESH_COOKIE_NAME] = tokens["refresh"]
        response = web.post("/api/v1/auth/refresh/", HTTP_X_REQUESTED_WITH="XMLHttpRequest")
        assert response.status_code == 401
        assert response.json()["code"] == "token_not_valid"


class TestMobileLogout:
    def test_logout_ends_this_device_only(self, api_client, agent):
        phone = mobile_login(api_client, agent).json()
        tablet = mobile_login(api_client, agent).json()
        assert api_client.post(LOGOUT, {"refresh": phone["refresh"]}, format="json").status_code == 204
        assert me(phone["access"]).status_code == 401
        assert refresh(api_client, phone["refresh"]).status_code == 401
        assert me(tablet["access"]).status_code == 200

    def test_logout_with_invalid_token_still_succeeds(self, api_client):
        assert api_client.post(LOGOUT, {"refresh": "nope"}, format="json").status_code == 204


class TestDevices:
    def test_lists_own_active_devices_and_marks_current(self, api_client, agent):
        phone = mobile_login(api_client, agent, device_name="Pixel").json()
        mobile_login(api_client, agent, device_name="iPad", platform="ios")
        mobile_login(api_client, AgentFactory(shop=agent.shop))  # someone else's device

        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {phone['access']}")
        devices = client.get(DEVICES).json()
        assert {d["name"] for d in devices} == {"Pixel", "iPad"}
        assert [d["name"] for d in devices if d["is_current"]] == ["Pixel"]

    def test_revoke_another_device(self, api_client, agent):
        phone = mobile_login(api_client, agent).json()
        tablet = mobile_login(api_client, agent, platform="ios").json()
        tablet_device = MobileDevice.objects.get(user=agent, platform="ios")

        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {phone['access']}")
        assert client.delete(f"{DEVICES}{tablet_device.pk}/").status_code == 204
        assert me(tablet["access"]).status_code == 401
        assert refresh(api_client, tablet["refresh"]).status_code == 401
        assert me(phone["access"]).status_code == 200
        assert AuditLog.objects.filter(action="auth.mobile_device_revoked").count() == 1

    def test_cannot_revoke_someone_elses_device(self, api_client, agent):
        mobile_login(api_client, agent)
        other = AgentFactory(shop=agent.shop)
        other_tokens = mobile_login(api_client, other).json()
        device = MobileDevice.objects.get(user=agent)

        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {other_tokens['access']}")
        assert client.delete(f"{DEVICES}{device.pk}/").status_code == 404
        assert MobileDevice.objects.get(pk=device.pk).is_active


class TestAppVersion:
    def test_public_and_configurable(self, api_client, settings):
        settings.MOBILE_MIN_VERSION = "1.2.0"
        settings.MOBILE_LATEST_VERSION = "1.4.1"
        body = APIClient().get(VERSION).json()
        assert body["min_supported"] == "1.2.0"
        assert body["latest"] == "1.4.1"
        assert set(body["store_url"]) == {"ios", "android"}
