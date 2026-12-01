import json

import pytest

ACCOUNT = "17841400000000001"
SECRET = "test-app-secret"


@pytest.fixture
def configured(settings):
    settings.INSTAGRAM_ACCOUNT_ID = ACCOUNT
    settings.INSTAGRAM_APP_SECRET = SECRET
    settings.INSTAGRAM_ACCESS_TOKEN = "env-token"
    settings.INSTAGRAM_VERIFY_TOKEN = "verify-me"
    return settings


@pytest.fixture
def ig(monkeypatch):
    """Every Graph API call is recorded as (method, url, headers, body); answers come from `replies`."""

    class Outbox(list):
        replies: dict = {}
        fail: dict = {}

    calls = Outbox()

    def fake_request(method, url, headers, body, timeout):
        calls.append((method, url, headers, json.loads(body) if body else None))
        for part, error in calls.fail.items():
            if part in url:
                raise error
        for part, reply in calls.replies.items():
            if part in url:
                return reply
        return {"id": "ok"}

    monkeypatch.setattr("apps.instagram.graph._request", fake_request)
    return calls


@pytest.fixture
def owner(super_admin):
    super_admin.telegram_chat_id = 7070
    super_admin.language = "uz"
    super_admin.save()
    return super_admin
