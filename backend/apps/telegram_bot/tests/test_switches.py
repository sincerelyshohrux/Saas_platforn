"""Platform-wide and per-shop bot switches."""

import uuid

import pytest

from apps.accounts.tests.factories import AgentFactory
from apps.audit.models import AuditLog
from apps.customers.tests.factories import CustomerFactory
from apps.shops.models import Shop
from apps.telegram_bot import switch
from apps.telegram_bot.handlers import handle_update
from apps.telegram_bot.tasks import send_message

from .test_telegram import (  # noqa: F401
    TG_ID,
    language_already_chosen,
    linked,
    message,
    sent,
    stocked,
    tma_client,
    tma_login,
)

pytestmark = pytest.mark.django_db

ADMIN_BOT = "/api/v1/admin/telegram/"
SHOP_SWITCH = "/api/v1/telegram/shop-switch/"


def order_payload(customer, product):
    return {"customer_id": str(customer.id), "items": [{"product_id": str(product.id), "quantity": "1"}]}


class TestPlatformSwitch:
    def test_only_super_admin(self, auth_client, shop_admin, super_admin):
        assert auth_client(shop_admin).get(ADMIN_BOT).status_code == 403
        body = auth_client(super_admin).get(ADMIN_BOT).json()
        assert body["enabled"] is True and body["paused_shops"] == 0

    def test_off_answers_paused_and_does_nothing(self, auth_client, super_admin, tg_outbox, run_commit):
        response = run_commit(auth_client(super_admin).post, ADMIN_BOT, {"enabled": False}, format="json")
        assert response.json()["enabled"] is False
        assert AuditLog.objects.filter(action="platform.telegram_bot").exists()
        run_commit(handle_update, message(text="/start"))
        run_commit(handle_update, message(text="/start"))  # second note within 10 minutes is skipped
        texts = [payload["text"] for payload in sent(tg_outbox)]
        assert len(texts) == 1 and "texnik ishlar" in texts[0]

    def test_off_drops_notifications(self, super_admin, tg_outbox):
        switch.set_bot_enabled(False, super_admin)
        send_message(1, "salom")
        assert sent(tg_outbox) == []
        send_message(1, "tizim xabari", system=True)
        assert len(sent(tg_outbox)) == 1

    def test_off_closes_the_mini_app(self, api_client, shop, linked, super_admin):  # noqa: F811
        client = tma_client(api_client, shop)
        assert client.get("/api/v1/tma/products/").status_code == 200
        switch.set_bot_enabled(False, super_admin)
        response = client.get("/api/v1/tma/products/")
        assert response.status_code == 403 and response.json()["code"] == "bot_paused"
        assert tma_login(api_client, shop).json()["code"] == "bot_paused"

    def test_off_blocks_new_links(self, auth_client, shop_admin, super_admin):
        switch.set_bot_enabled(False, super_admin)
        client = auth_client(shop_admin)
        assert client.get("/api/v1/telegram/link/").json()["bot_enabled"] is False
        response = client.post("/api/v1/telegram/link/")
        assert response.status_code == 409 and response.json()["code"] == "bot_paused"

    def test_back_on(self, auth_client, super_admin):
        client = auth_client(super_admin)
        client.post(ADMIN_BOT, {"enabled": False}, format="json")
        assert client.post(ADMIN_BOT, {"enabled": True}, format="json").json()["enabled"] is True
        assert switch.bot_enabled() is True


class TestShopSwitch:
    def test_only_shop_admin(self, auth_client, agent, shop_admin):
        assert auth_client(agent).post(SHOP_SWITCH, {"enabled": False}, format="json").status_code == 403
        response = auth_client(shop_admin).post(SHOP_SWITCH, {"enabled": False}, format="json")
        assert response.json() == {"enabled": False}
        assert Shop.objects.get(pk=shop_admin.shop_id).telegram_enabled is False
        assert AuditLog.objects.filter(action="shop.telegram", shop_id=shop_admin.shop_id).exists()

    def test_off_stops_only_this_shops_order_alerts(
        self, auth_client, shop, shop_admin, other_shop, tg_outbox, django_capture_on_commit_callbacks
    ):
        from apps.accounts.tests.factories import UserFactory

        shop_admin.telegram_chat_id = 9001
        shop_admin.save()
        other_admin = UserFactory(shop=other_shop, telegram_chat_id=9002)
        switch.set_shop_enabled(shop, False, shop_admin)
        for owner, admin in ((shop, shop_admin), (other_shop, other_admin)):
            agent = AgentFactory(shop=owner)
            with django_capture_on_commit_callbacks(execute=True):
                response = auth_client(agent).post(
                    "/api/v1/orders/",
                    order_payload(CustomerFactory(shop=owner), stocked(owner)),
                    format="json",
                    HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()),
                )
            assert response.status_code == 201
        assert [payload["chat_id"] for payload in sent(tg_outbox)] == [9002]

    def test_off_closes_this_shops_mini_app_and_invites(
        self,
        api_client,
        auth_client,
        shop,
        shop_admin,
        linked,  # noqa: F811
    ):
        client = tma_client(api_client, shop)
        switch.set_shop_enabled(shop, False, shop_admin)
        assert client.get("/api/v1/tma/products/").json()["code"] == "shop_bot_paused"
        invite = auth_client(shop_admin).post(
            f"/api/v1/customers/{CustomerFactory(shop=shop).id}/telegram-invite/"
        )
        assert invite.status_code == 409 and invite.json()["code"] == "shop_bot_paused"

    def test_off_hides_shop_from_welcome_and_refuses_location(
        self,
        shop,
        shop_admin,
        tg_outbox,
        run_commit,
        linked,  # noqa: F811
    ):
        driver = AgentFactory(shop=shop, telegram_chat_id=5005)
        switch.set_shop_enabled(shop, False, shop_admin)
        run_commit(handle_update, message(text="/start"))
        run_commit(
            handle_update,
            message(chat_id=driver.telegram_chat_id, location={"latitude": 41.3, "longitude": 69.2}),
        )
        replies = sent(tg_outbox)
        assert "inline_keyboard" not in str(replies[0].get("reply_markup"))  # no shop button
        assert "o'chirgan" in replies[1]["text"]
