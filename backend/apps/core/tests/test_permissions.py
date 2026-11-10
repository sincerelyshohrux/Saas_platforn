from datetime import timedelta

import pytest
from django.utils import timezone

from apps.accounts.tokens import issue_tokens
from apps.core.roles import Role

pytestmark = [pytest.mark.django_db, pytest.mark.urls("apps.core.tests.urls")]


def test_active_shop_admin_allowed(auth_client, shop_admin):
    assert auth_client(shop_admin).get("/t/ping/").status_code == 200


def test_super_admin_allowed_without_shop(auth_client, super_admin):
    client = auth_client(super_admin)
    assert client.get("/t/ping/").status_code == 200
    assert client.get("/t/admin-only/").status_code == 200


class TestPasswordChangeRequired:
    def test_blocks_regular_endpoints(self, auth_client, shop_admin):
        shop_admin.must_change_password = True
        shop_admin.save()
        response = auth_client(shop_admin).get("/t/ping/")
        assert response.status_code == 403
        assert response.json()["code"] == "password_change_required"

    def test_allows_exempt_endpoints(self, auth_client, shop_admin):
        shop_admin.must_change_password = True
        shop_admin.save()
        assert auth_client(shop_admin).get("/t/pending-ok/").status_code == 200

    def test_applies_to_super_admin_too(self, auth_client, super_admin):
        super_admin.must_change_password = True
        super_admin.save()
        assert auth_client(super_admin).get("/t/ping/").json()["code"] == "password_change_required"


def test_blocked_shop(auth_client, shop_admin, agent):
    shop_admin.shop.is_active = False
    shop_admin.shop.save()
    for user in (shop_admin, agent):
        response = auth_client(user).get("/t/ping/")
        assert response.status_code == 403
        assert response.json()["code"] == "shop_blocked"


class TestExpiredSubscription:
    @pytest.fixture(autouse=True)
    def expire(self, shop):
        shop.plan_expires_at = timezone.now() - timedelta(minutes=1)
        shop.save()

    def test_shop_admin_read_only(self, auth_client, shop_admin):
        client = auth_client(shop_admin)
        assert client.get("/t/ping/").status_code == 200
        response = client.post("/t/ping/", {}, format="json")
        assert response.status_code == 403
        assert response.json()["code"] == "subscription_expired"

    def test_agent_fully_blocked(self, auth_client, agent):
        response = auth_client(agent).get("/t/ping/")
        assert response.status_code == 403
        assert response.json()["code"] == "subscription_expired"

    def test_customer_fully_blocked(self, auth_client, shop):
        from apps.accounts.tests.factories import UserFactory

        customer = UserFactory(shop=shop, role=Role.CUSTOMER)
        assert auth_client(customer).get("/t/ping/").json()["code"] == "subscription_expired"


def test_unlimited_subscription(auth_client, shop_admin):
    shop_admin.shop.plan_expires_at = None
    shop_admin.shop.save()
    assert auth_client(shop_admin).post("/t/ping/", {}, format="json").status_code == 201


class TestTokenVersion:
    def test_bump_invalidates_existing_tokens(self, api_client, shop_admin):
        access, _ = issue_tokens(shop_admin)
        api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
        assert api_client.get("/t/ping/").status_code == 200

        shop_admin.bump_token_version()
        response = api_client.get("/t/ping/")
        assert response.status_code == 401
        assert response.json()["code"] == "token_not_valid"

    def test_new_token_after_bump_works(self, auth_client, shop_admin):
        shop_admin.bump_token_version()
        assert shop_admin.token_version == 1
        assert auth_client(shop_admin).get("/t/ping/").status_code == 200

    def test_inactive_user_rejected(self, auth_client, shop_admin):
        client = auth_client(shop_admin)
        shop_admin.is_active = False
        shop_admin.save()
        assert client.get("/t/ping/").status_code == 401

    def test_token_without_version_claim_rejected(self, api_client, shop_admin):
        from rest_framework_simplejwt.tokens import AccessToken

        token = AccessToken.for_user(shop_admin)  # no "tv" claim
        api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        assert api_client.get("/t/ping/").status_code == 401


def test_auth_loads_user_and_shop_in_one_query(api_client, shop_admin, django_assert_num_queries):
    access, _ = issue_tokens(shop_admin)
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
    with django_assert_num_queries(1):
        assert api_client.get("/t/ping/").status_code == 200
