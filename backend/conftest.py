import pytest
from rest_framework.test import APIClient

from apps.accounts.tokens import issue_tokens


@pytest.fixture(autouse=True)
def _clear_cache():
    """Lockout counters, throttles and cached responses must not leak between tests."""
    from django.core.cache import cache

    cache.clear()
    yield
    cache.clear()


@pytest.fixture(autouse=True)
def _private_media_root(settings, tmp_path):
    """Receipts and import files go to a throwaway folder (never the developer's real one)."""
    settings.PRIVATE_MEDIA_ROOT = tmp_path / "private_media"


@pytest.fixture(autouse=True)
def tg_outbox(monkeypatch):
    """Never call the real Telegram API in tests: every Bot API call is recorded here as (method, payload)."""
    calls: list[tuple[str, dict]] = []

    def fake_post(method, payload, timeout, files=None):
        calls.append((method, {**payload, "files": files} if files else payload))
        return {"message_id": len(calls)} if method == "sendMessage" else True

    monkeypatch.setattr("apps.telegram_bot.bot_api._post", fake_post)
    return calls


@pytest.fixture
def api_client() -> APIClient:
    return APIClient()


@pytest.fixture
def auth_client():
    """auth_client(user) → APIClient authenticated with a real JWT (exercises token_version checks)."""

    def make(user) -> APIClient:
        client = APIClient()
        access, _ = issue_tokens(user)
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
        return client

    return make


@pytest.fixture
def shop(db):
    from apps.shops.tests.factories import ShopFactory

    return ShopFactory()


@pytest.fixture
def other_shop(db):
    from apps.shops.tests.factories import ShopFactory

    return ShopFactory()


@pytest.fixture
def shop_admin(shop):
    from apps.accounts.tests.factories import UserFactory

    return UserFactory(shop=shop)


@pytest.fixture
def agent(shop):
    from apps.accounts.tests.factories import AgentFactory

    return AgentFactory(shop=shop)


@pytest.fixture
def other_shop_admin(other_shop):
    from apps.accounts.tests.factories import UserFactory

    return UserFactory(shop=other_shop)


@pytest.fixture
def super_admin(db):
    from apps.accounts.tests.factories import SuperAdminFactory

    return SuperAdminFactory()
