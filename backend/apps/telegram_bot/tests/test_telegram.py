import json
import time
import uuid
from datetime import timedelta
from decimal import Decimal as D

import pytest
from django.conf import settings
from django.utils import timezone

from apps.accounts.models import User
from apps.accounts.tests.factories import AgentFactory, DriverFactory, UserFactory
from apps.agents.models import AgentLastLocation
from apps.catalog.tests.factories import ProductFactory
from apps.core.roles import Role
from apps.customers.tests.factories import CustomerFactory
from apps.inventory.models import MovementKind
from apps.inventory.services import StockChange, apply_stock_changes
from apps.orders.models import Order, OrderSource
from apps.telegram_bot import initdata, links
from apps.telegram_bot.handlers import handle_update
from apps.telegram_bot.models import CustomerInvite, TelegramLinkToken
from apps.telegram_bot.tasks import send_message, subscription_reminders
from apps.telegram_bot.texts import TEXTS, money

pytestmark = pytest.mark.django_db

WEBHOOK = f"/api/v1/telegram/webhook/{settings.TELEGRAM_WEBHOOK_SECRET}/"
TG_ID = 777000111


@pytest.fixture(autouse=True)
def language_already_chosen(monkeypatch):
    """These tests are about linking and ordering; the first-visit language picker has its own tests."""
    monkeypatch.setattr("apps.telegram_bot.handlers.needs_language", lambda chosen: False)


def stocked(shop, qty="100", **kwargs):
    product = ProductFactory(shop=shop, **kwargs)
    apply_stock_changes(shop.id, [StockChange(product.id, D(qty), MovementKind.IN)])
    product.refresh_from_db()
    return product


def init_data(tg_id=TG_ID, *, auth_date=None, token=None, **user_extra) -> str:
    user = {"id": tg_id, "first_name": "Ali", "username": "ali_shop", "language_code": "uz", **user_extra}
    fields = {
        "auth_date": str(int(auth_date if auth_date is not None else time.time())),
        "query_id": "AAH",
        "user": json.dumps(user, separators=(",", ":")),
    }
    return initdata.sign(fields, token or settings.TELEGRAM_BOT_TOKEN)


_update_id = iter(range(1, 10**9))


def message(chat_id=TG_ID, text=None, *, edited=False, chat_type="private", sender_id=None, **extra) -> dict:
    body = {
        "message_id": 1,
        "date": int(time.time()),
        "chat": {"id": chat_id, "type": chat_type},
        "from": {"id": sender_id or chat_id, "is_bot": False, "first_name": "Ali", "username": "ali_shop"},
        **extra,
    }
    if text is not None:
        body["text"] = text
    return {"update_id": next(_update_id), ("edited_message" if edited else "message"): body}


def sent(outbox, method="sendMessage"):
    return [payload for name, payload in outbox if name == method]


def token_from(url: str, prefix: str) -> str:
    return url.split(f"?start={prefix}", 1)[1]


# ---------------------------------------------------------------------------------------------- initData


class TestInitData:
    def test_valid(self):
        user = initdata.validate(init_data())
        assert user["id"] == TG_ID

    def test_tampered_user_is_rejected(self):
        data = init_data().replace("ali_shop", "hacker")
        with pytest.raises(initdata.InvalidInitData):
            initdata.validate(data)

    def test_other_bot_token_is_rejected(self):
        with pytest.raises(initdata.InvalidInitData):
            initdata.validate(init_data(token="999:OTHER"))

    def test_too_old_is_rejected(self):
        with pytest.raises(initdata.InvalidInitData):
            initdata.validate(init_data(auth_date=time.time() - 3700))

    def test_future_is_rejected(self):
        with pytest.raises(initdata.InvalidInitData):
            initdata.validate(init_data(auth_date=time.time() + 600))

    @pytest.mark.parametrize("raw", ["", "hash=abc", "user=%7B%7D&auth_date=1", "a=1&a=2&hash=x"])
    def test_garbage(self, raw):
        with pytest.raises(initdata.InvalidInitData):
            initdata.validate(raw)

    def test_bot_user_is_rejected(self):
        with pytest.raises(initdata.InvalidInitData):
            initdata.validate(init_data(is_bot=True))


def test_texts_have_the_same_keys_in_every_language():
    keys = set(TEXTS["uz"])
    assert set(TEXTS["ru"]) == keys and set(TEXTS["en"]) == keys


@pytest.mark.parametrize(
    ("value", "expected"),
    [(D("6000"), "6 000"), (D("52000.40"), "52 000,40"), (D("1234567.5"), "1 234 567,50")],
)
def test_money(value, expected):
    assert money(value) == expected


# ---------------------------------------------------------------------------------------------- webhook


class TestWebhook:
    def test_wrong_path_secret(self, api_client):
        response = api_client.post(
            "/api/v1/telegram/webhook/nope/", {}, format="json", HTTP_X_TELEGRAM_BOT_API_SECRET_TOKEN="nope"
        )
        assert response.status_code == 403

    def test_missing_header(self, api_client):
        assert api_client.post(WEBHOOK, message(text="/start"), format="json").status_code == 403

    def test_start_for_a_stranger_only_explains(
        self, api_client, tg_outbox, django_capture_on_commit_callbacks
    ):
        with django_capture_on_commit_callbacks(execute=True):
            response = api_client.post(
                WEBHOOK,
                message(text="/start"),
                format="json",
                HTTP_X_TELEGRAM_BOT_API_SECRET_TOKEN=settings.TELEGRAM_WEBHOOK_SECRET,
            )
        assert response.status_code == 200
        (reply,) = sent(tg_outbox)
        assert reply["chat_id"] == TG_ID and "taklif havolasini" in reply["text"]
        assert "reply_markup" not in reply

    def test_handler_crash_still_answers_200(self, api_client, monkeypatch):
        monkeypatch.setattr("apps.telegram_bot.views.handle_update", lambda update: 1 / 0)
        response = api_client.post(
            WEBHOOK, message(text="/start"), format="json",
            HTTP_X_TELEGRAM_BOT_API_SECRET_TOKEN=settings.TELEGRAM_WEBHOOK_SECRET,
        )  # fmt: skip
        assert response.status_code == 200

    def test_redelivered_update_is_processed_once(self, tg_outbox, run_commit):
        update = message(text="/start")
        run_commit(handle_update, update)
        run_commit(handle_update, update)
        assert len(sent(tg_outbox)) == 1

    def test_group_chats_and_forwarded_senders_are_ignored(self, tg_outbox, run_commit):
        run_commit(handle_update, message(chat_id=-100, text="/start", chat_type="group", sender_id=TG_ID))
        run_commit(handle_update, message(chat_id=TG_ID, text="/start", sender_id=TG_ID + 1))
        assert sent(tg_outbox) == []


# ---------------------------------------------------------------------------------------------- staff link


class TestStaffLink:
    def test_status_create_and_link(self, auth_client, shop_admin, tg_outbox, run_commit):
        client = auth_client(shop_admin)
        status = client.get("/api/v1/telegram/link/").json()
        assert status == {
            "linked": False,
            "configured": True,
            "bot_username": "KarvonTestBot",
            "bot_enabled": True,
            "shop_enabled": True,
        }
        created = client.post("/api/v1/telegram/link/")
        assert created.status_code == 201
        url = created.json()["url"]
        assert url.startswith("https://t.me/KarvonTestBot?start=lnk_")
        token = token_from(url, "lnk_")
        assert len(token) <= 60 and TelegramLinkToken.objects.get().token_hash != token  # stored hashed

        run_commit(handle_update, message(chat_id=5001, text=f"/start lnk_{token}"))
        shop_admin.refresh_from_db()
        assert shop_admin.telegram_chat_id == 5001
        assert "ulandi" in sent(tg_outbox)[-1]["text"]
        assert client.get("/api/v1/telegram/link/").json()["linked"] is True

    def test_token_is_single_use(self, shop_admin, agent, tg_outbox, run_commit):
        url, _ = links.create_staff_link(shop_admin)
        token = token_from(url, "lnk_")
        run_commit(handle_update, message(chat_id=5001, text=f"/start lnk_{token}"))
        run_commit(handle_update, message(chat_id=5002, text=f"/start lnk_{token}"))
        shop_admin.refresh_from_db()
        assert shop_admin.telegram_chat_id == 5001
        assert "yaroqsiz" in sent(tg_outbox)[-1]["text"]

    def test_expired_token(self, shop_admin, tg_outbox, run_commit):
        url, _ = links.create_staff_link(shop_admin)
        TelegramLinkToken.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
        run_commit(handle_update, message(chat_id=5001, text=f"/start lnk_{token_from(url, 'lnk_')}"))
        shop_admin.refresh_from_db()
        assert shop_admin.telegram_chat_id is None

    def test_new_link_replaces_the_old_one(self, shop_admin, run_commit):
        first, _ = links.create_staff_link(shop_admin)
        links.create_staff_link(shop_admin)
        run_commit(handle_update, message(chat_id=5001, text=f"/start lnk_{token_from(first, 'lnk_')}"))
        shop_admin.refresh_from_db()
        assert shop_admin.telegram_chat_id is None

    def test_a_chat_belongs_to_one_staff_account(self, shop_admin, agent, run_commit):
        for user in (shop_admin, agent):
            url, _ = links.create_staff_link(user)
            run_commit(handle_update, message(chat_id=5001, text=f"/start lnk_{token_from(url, 'lnk_')}"))
        shop_admin.refresh_from_db()
        agent.refresh_from_db()
        assert shop_admin.telegram_chat_id is None and agent.telegram_chat_id == 5001

    def test_unlink(self, auth_client, shop_admin):
        shop_admin.telegram_chat_id = 5001
        shop_admin.save()
        assert auth_client(shop_admin).delete("/api/v1/telegram/link/").status_code == 204
        shop_admin.refresh_from_db()
        assert shop_admin.telegram_chat_id is None

    def test_owner_links_to_receive_receipts(self, auth_client, super_admin, tg_outbox, run_commit):
        client = auth_client(super_admin)
        assert client.get("/api/v1/telegram/link/").json()["shop_enabled"] is True
        created = client.post("/api/v1/telegram/link/")
        assert created.status_code == 201
        token = token_from(created.json()["url"], "lnk_")
        run_commit(handle_update, message(chat_id=5009, text=f"/start lnk_{token}"))
        super_admin.refresh_from_db()
        assert super_admin.telegram_chat_id == 5009
        assert "cheki" in sent(tg_outbox)[-1]["text"]

    def test_driver_can_link_and_customer_cannot(self, auth_client, shop):
        driver = DriverFactory(shop=shop)
        assert auth_client(driver).post("/api/v1/telegram/link/").status_code == 201
        customer_user = UserFactory(shop=shop, role=Role.CUSTOMER)
        assert auth_client(customer_user).post("/api/v1/telegram/link/").status_code == 403


# ---------------------------------------------------------------------------------------------- live location


class TestLiveLocation:
    def location(self, chat_id, *, edited=False, live=True, lat=41.3111, lng=69.2797):
        loc = {"latitude": lat, "longitude": lng, "horizontal_accuracy": 15}
        if live:
            loc["live_period"] = 28800
        return message(chat_id=chat_id, edited=edited, location=loc, edit_date=int(time.time()))

    def test_driver_live_location_becomes_a_ping(self, shop, tg_outbox, run_commit):
        driver = DriverFactory(shop=shop, telegram_chat_id=6001)
        run_commit(handle_update, self.location(6001))
        last = AgentLastLocation.objects.get(agent=driver)
        assert last.latitude == D("41.311100") and last.accuracy == 15
        assert "Jonli joylashuv" in sent(tg_outbox)[-1]["text"]

    def test_edited_updates_move_the_point_without_replies(self, shop, tg_outbox, run_commit):
        from django.core.cache import cache

        driver = DriverFactory(shop=shop, telegram_chat_id=6001)
        run_commit(handle_update, self.location(6001))
        cache.delete(f"agent:ping:{driver.id}")  # the 30 s ping throttle
        run_commit(handle_update, self.location(6001, edited=True, lat=41.32))
        assert AgentLastLocation.objects.get(agent=driver).latitude == D("41.320000")
        assert len(sent(tg_outbox)) == 1

    def test_unknown_chat_is_refused(self, tg_outbox, run_commit):
        run_commit(handle_update, self.location(6999))
        assert AgentLastLocation.objects.count() == 0
        assert "faqat" in sent(tg_outbox)[-1]["text"]

    def test_shop_admin_location_is_not_tracked(self, shop_admin, run_commit):
        shop_admin.telegram_chat_id = 6001
        shop_admin.save()
        run_commit(handle_update, self.location(6001))
        assert AgentLastLocation.objects.count() == 0


# ---------------------------------------------------------------------------------------------- invites


class TestCustomerInvite:
    def test_only_shop_admin_creates_invites(self, auth_client, shop, shop_admin, agent):
        customer = CustomerFactory(shop=shop)
        url = f"/api/v1/customers/{customer.id}/telegram-invite/"
        assert auth_client(agent).post(url).status_code == 403
        response = auth_client(shop_admin).post(url)
        assert response.status_code == 201
        body = response.json()
        assert body["url"].startswith("https://t.me/KarvonTestBot?start=inv_")
        assert body["qr_svg"].startswith("<svg") and 'xmlns="http://www.w3.org/2000/svg"' in body["qr_svg"]

    def test_other_shop_customer_is_404(self, auth_client, shop_admin, other_shop):
        customer = CustomerFactory(shop=other_shop)
        response = auth_client(shop_admin).post(f"/api/v1/customers/{customer.id}/telegram-invite/")
        assert response.status_code == 404

    def test_invite_binds_the_telegram_account(self, auth_client, shop, shop_admin, tg_outbox, run_commit):
        customer = CustomerFactory(shop=shop)
        url, _ = links.create_invite(customer, shop_admin)
        run_commit(handle_update, message(text=f"/start inv_{token_from(url, 'inv_')}"))
        customer.refresh_from_db()
        assert customer.telegram_id == TG_ID and customer.telegram_username == "ali_shop"
        reply = sent(tg_outbox)[0]
        button = reply["reply_markup"]["inline_keyboard"][0][0]
        assert button["web_app"]["url"] == f"https://miniapp.test/tma.html?shop={shop.slug}"
        assert sent(tg_outbox, "setChatMenuButton")[0]["chat_id"] == TG_ID
        detail = auth_client(shop_admin).get(f"/api/v1/customers/{customer.id}/").json()
        assert detail["telegram_linked"] is True

    def test_invite_is_single_use(self, shop, shop_admin, run_commit):
        customer = CustomerFactory(shop=shop)
        url, _ = links.create_invite(customer, shop_admin)
        token = token_from(url, "inv_")
        run_commit(handle_update, message(text=f"/start inv_{token}"))
        run_commit(handle_update, message(chat_id=TG_ID + 5, text=f"/start inv_{token}"))
        customer.refresh_from_db()
        assert customer.telegram_id == TG_ID

    def test_expired_invite(self, shop, shop_admin, run_commit):
        customer = CustomerFactory(shop=shop)
        url, _ = links.create_invite(customer, shop_admin)
        CustomerInvite.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
        run_commit(handle_update, message(text=f"/start inv_{token_from(url, 'inv_')}"))
        customer.refresh_from_db()
        assert customer.telegram_id is None

    def test_same_account_cannot_be_two_customers_of_one_shop(self, shop, shop_admin, tg_outbox, run_commit):
        CustomerFactory(shop=shop, telegram_id=TG_ID)
        second = CustomerFactory(shop=shop)
        url, _ = links.create_invite(second, shop_admin)
        run_commit(handle_update, message(text=f"/start inv_{token_from(url, 'inv_')}"))
        second.refresh_from_db()
        assert second.telegram_id is None
        assert "boshqa mijozga" in sent(tg_outbox)[-1]["text"]
        assert CustomerInvite.objects.get(customer=second).used_at is None

    def test_same_account_can_be_customer_of_two_shops(
        self, shop, other_shop, shop_admin, other_shop_admin, run_commit
    ):
        for owner, admin in ((shop, shop_admin), (other_shop, other_shop_admin)):
            customer = CustomerFactory(shop=owner)
            url, _ = links.create_invite(customer, admin)
            run_commit(handle_update, message(text=f"/start inv_{token_from(url, 'inv_')}"))
            customer.refresh_from_db()
            assert customer.telegram_id == TG_ID

    def test_start_lists_the_customers_shops(self, shop, tg_outbox, run_commit):
        CustomerFactory(shop=shop, telegram_id=TG_ID)
        run_commit(handle_update, message(text="/start"))
        markup = sent(tg_outbox)[-1]["reply_markup"]["inline_keyboard"]
        assert markup[0][0]["web_app"]["url"].endswith(f"shop={shop.slug}")


# ---------------------------------------------------------------------------------------------- Mini App


@pytest.fixture
def linked(shop):
    return CustomerFactory(shop=shop, telegram_id=TG_ID, telegram_username="ali_shop")


def tma_login(api_client, shop, **kwargs):
    return api_client.post(
        "/api/v1/tma/auth/", {"init_data": init_data(**kwargs), "shop": shop.slug}, format="json"
    )


def tma_client(api_client, shop):
    access = tma_login(api_client, shop).json()["access"]
    from rest_framework.test import APIClient

    client = APIClient()
    client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
    return client


class TestTmaAuth:
    def test_invited_customer_signs_in(self, api_client, shop, linked):
        response = tma_login(api_client, shop)
        assert response.status_code == 200
        body = response.json()
        assert body["customer"]["id"] == str(linked.id) and body["shop"]["slug"] == shop.slug
        linked.refresh_from_db()
        user = User.objects.get(pk=linked.user_id)
        assert user.role == Role.CUSTOMER and not user.has_usable_password() and user.shop_id == shop.id
        # Second sign-in reuses the same user.
        tma_login(api_client, shop)
        assert User.objects.filter(role=Role.CUSTOMER).count() == 1

    def test_token_lifetimes(self, api_client, shop, linked):
        from rest_framework_simplejwt.tokens import AccessToken, RefreshToken

        body = tma_login(api_client, shop).json()
        now = time.time()
        assert AccessToken(body["access"])["exp"] - now <= 15 * 60 + 5
        assert RefreshToken(body["refresh"])["exp"] - now <= 24 * 3600 + 5

    def test_stranger_is_not_invited(self, api_client, shop):
        response = tma_login(api_client, shop)
        assert response.status_code == 403 and response.json()["code"] == "not_invited"

    def test_customer_of_another_shop_cannot_open_this_shop(self, api_client, shop, other_shop):
        CustomerFactory(shop=other_shop, telegram_id=TG_ID)
        assert tma_login(api_client, shop).json()["code"] == "not_invited"

    def test_forged_init_data(self, api_client, shop, linked):
        response = api_client.post(
            "/api/v1/tma/auth/", {"init_data": init_data(token="1:X"), "shop": shop.slug}, format="json"
        )
        assert response.status_code == 403 and response.json()["code"] == "invalid_init_data"

    def test_inactive_customer_and_blocked_shop(self, api_client, shop, linked):
        linked.is_active = False
        linked.save()
        assert tma_login(api_client, shop).status_code == 403
        linked.is_active = True
        linked.save()
        shop.is_active = False
        shop.save()
        assert tma_login(api_client, shop).json()["code"] == "shop_blocked"

    def test_expired_subscription(self, api_client, shop, linked):
        shop.plan_expires_at = timezone.now() - timedelta(days=1)
        shop.save()
        assert tma_login(api_client, shop).json()["code"] == "subscription_expired"

    def test_refresh_rotates_and_old_refresh_dies(self, api_client, shop, linked):
        refresh = tma_login(api_client, shop).json()["refresh"]
        first = api_client.post("/api/v1/tma/refresh/", {"refresh": refresh}, format="json")
        assert first.status_code == 200 and first.json()["refresh"] != refresh
        again = api_client.post("/api/v1/tma/refresh/", {"refresh": refresh}, format="json")
        assert again.status_code == 403

    def test_staff_refresh_token_is_not_accepted(self, api_client, shop_admin):
        from apps.accounts.tokens import issue_tokens

        _, refresh = issue_tokens(shop_admin)
        assert api_client.post("/api/v1/tma/refresh/", {"refresh": refresh}, format="json").status_code == 403

    def test_unlink_ends_the_session_at_once(self, api_client, auth_client, shop, shop_admin, linked):
        client = tma_client(api_client, shop)
        assert client.get("/api/v1/tma/me/").status_code == 200
        assert auth_client(shop_admin).delete(f"/api/v1/customers/{linked.id}/telegram/").status_code == 204
        assert client.get("/api/v1/tma/me/").status_code == 401
        assert tma_login(api_client, shop).json()["code"] == "not_invited"

    def test_customer_token_cannot_use_staff_endpoints(self, api_client, shop, linked):
        client = tma_client(api_client, shop)
        for url in ("/api/v1/orders/", "/api/v1/customers/", "/api/v1/products/", "/api/v1/telegram/link/"):
            assert client.get(url).status_code == 403, url

    def test_staff_cannot_use_mini_app_endpoints(self, auth_client, shop_admin):
        assert auth_client(shop_admin).get("/api/v1/tma/products/").status_code == 403


class TestTmaShopping:
    def test_catalog_hides_cost_and_stock(self, api_client, shop, other_shop, linked):
        stocked(shop, name="Sovun Ariel")
        ProductFactory(shop=shop, name="Tugagan")
        ProductFactory(shop=shop, name="Arxiv", is_active=False)
        ProductFactory(shop=other_shop, name="Begona")
        client = tma_client(api_client, shop)
        rows = client.get("/api/v1/tma/products/").json()["results"]
        assert [row["name"] for row in rows] == ["Sovun Ariel", "Tugagan"]
        assert rows[0]["in_stock"] is True and rows[1]["in_stock"] is False
        assert "cost_price" not in rows[0] and "stock" not in rows[0]
        assert client.get("/api/v1/tma/products/?search=ariel").json()["count"] == 1
        assert client.get("/api/v1/tma/products/?category=bad").json()["count"] == 0

    def test_preview_and_order(
        self, api_client, shop, shop_admin, linked, tg_outbox, django_capture_on_commit_callbacks
    ):
        product = stocked(shop, price=D("13000.10"))
        shop_admin.telegram_chat_id = 9001
        shop_admin.save()
        client = tma_client(api_client, shop)
        items = [{"product_id": str(product.id), "quantity": "4"}]
        preview = client.post("/api/v1/tma/cart/preview/", {"items": items}, format="json")
        assert preview.status_code == 200 and preview.json()["total"] == "52000.40"
        line = preview.json()["lines"][0]
        assert line["short"] is False and "stock" not in line and "shortage" not in line
        many = [{"product_id": str(product.id), "quantity": "500"}]
        short = client.post("/api/v1/tma/cart/preview/", {"items": many}, format="json").json()
        assert short["lines"][0]["short"] is True

        key = str(uuid.uuid4())
        body = {"items": items, "latitude": "41.311081", "longitude": "69.240562", "accuracy": 12,
                "address": "Chilonzor 5", "comment": "Ertalab"}  # fmt: skip
        with django_capture_on_commit_callbacks(execute=True):
            response = client.post("/api/v1/tma/orders/", body, format="json", HTTP_IDEMPOTENCY_KEY=key)
        assert response.status_code == 201, response.json()
        order = Order.objects.get()
        assert (
            order.source == OrderSource.TELEGRAM and order.paid_amount == 0 and order.customer_id == linked.id
        )
        assert order.latitude == D("41.311081") and order.address == "Chilonzor 5"
        linked.refresh_from_db()
        assert linked.latitude == D("41.311081") and linked.balance == D("52000.40")
        note, receipt = sent(tg_outbox)
        assert note["chat_id"] == 9001 and "#1" in note["text"] and "52 000,40" in note["text"]
        assert "Telegram" in note["text"] and "lokatsiya" in note["text"]
        # The customer gets a receipt: text, then the PDF.
        assert receipt["chat_id"] == TG_ID and "#1" in receipt["text"] and "52 000,40" in receipt["text"]
        assert "📞" in note["text"] and "maps.google.com/?q=41.311081,69.240562" in note["text"]
        assert "Chilonzor 5" in note["text"]
        (document,) = [item for item in sent(tg_outbox, "sendDocument") if item["chat_id"] == TG_ID]
        assert document["files"]["document"][1].startswith(b"%PDF")
        # Replay with the same key: same order, no second notification or receipt.
        with django_capture_on_commit_callbacks(execute=True):
            replay = client.post("/api/v1/tma/orders/", body, format="json", HTTP_IDEMPOTENCY_KEY=key)
        assert replay.json()["id"] == response.json()["id"] and Order.objects.count() == 1
        assert len(sent(tg_outbox)) == 2 and len(sent(tg_outbox, "sendDocument")) == 2

    def test_existing_pin_is_kept(self, api_client, shop, linked):
        linked.latitude, linked.longitude = D("41.1"), D("69.1")
        linked.save()
        product = stocked(shop)
        body = {
            "items": [{"product_id": str(product.id), "quantity": "1"}],
            "latitude": "41.2",
            "longitude": "69.2",
        }
        client = tma_client(api_client, shop)
        assert client.post("/api/v1/tma/orders/", body, format="json",
                           HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4())).status_code == 201  # fmt: skip
        linked.refresh_from_db()
        assert linked.latitude == D("41.100000")

    def test_location_is_required(self, api_client, shop, linked):
        product = stocked(shop)
        client = tma_client(api_client, shop)
        response = client.post(
            "/api/v1/tma/orders/",
            {"items": [{"product_id": str(product.id), "quantity": "1"}]},
            format="json",
            HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()),
        )
        assert response.status_code == 400 and "latitude" in response.json()["fields"]

    def test_other_shop_product_is_refused(self, api_client, shop, other_shop, linked):
        foreign = stocked(other_shop)
        client = tma_client(api_client, shop)
        response = client.post(
            "/api/v1/tma/cart/preview/",
            {"items": [{"product_id": str(foreign.id), "quantity": "1"}]},
            format="json",
        )
        assert response.status_code in (400, 404)

    def test_my_orders_are_only_mine(self, api_client, auth_client, shop, shop_admin, linked):
        product = stocked(shop)
        neighbour = CustomerFactory(shop=shop)
        auth_client(shop_admin).post(
            "/api/v1/orders/",
            {"customer_id": str(neighbour.id), "items": [{"product_id": str(product.id), "quantity": "1"}]},
            format="json",
            HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()),
        )
        mine = (
            auth_client(shop_admin)
            .post(
                "/api/v1/orders/",
                {"customer_id": str(linked.id), "items": [{"product_id": str(product.id), "quantity": "2"}]},
                format="json",
                HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()),
            )
            .json()
        )
        client = tma_client(api_client, shop)
        rows = client.get("/api/v1/tma/orders/").json()["results"]
        assert [row["id"] for row in rows] == [mine["id"]]
        detail = client.get(f"/api/v1/tma/orders/{mine['id']}/").json()
        assert detail["items"][0]["quantity"] == "2.000" and "cost_price" not in json.dumps(detail)
        other = Order.objects.exclude(pk=mine["id"]).get()
        assert client.get(f"/api/v1/tma/orders/{other.id}/").status_code == 404

    def test_me_shows_balance(self, api_client, shop, linked):
        body = tma_client(api_client, shop).get("/api/v1/tma/me/").json()
        assert body["customer"]["balance"] == "0.00" and body["shop"]["name"] == shop.name


# ---------------------------------------------------------------------------------------------- notifications


class TestNotifications:
    def test_every_new_order_goes_to_every_linked_admin(
        self, auth_client, shop, shop_admin, tg_outbox, django_capture_on_commit_callbacks
    ):
        other_admin = UserFactory(shop=shop, telegram_chat_id=9002, language="ru")
        shop_admin.telegram_chat_id = 9001
        shop_admin.save()
        agent = AgentFactory(shop=shop, full_name="Sardor Agent")
        customer = CustomerFactory(shop=shop)
        product = stocked(shop)
        UserFactory(telegram_chat_id=9999)  # admin of another shop
        with django_capture_on_commit_callbacks(execute=True):
            auth_client(agent).post(
                "/api/v1/orders/",
                {
                    "customer_id": str(customer.id),
                    "items": [{"product_id": str(product.id), "quantity": "1"}],
                },
                format="json",
                HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()),
            )
        messages = {payload["chat_id"]: payload["text"] for payload in sent(tg_outbox)}
        assert set(messages) == {9001, 9002}
        assert "Sardor Agent" in messages[9001] and "Новый заказ" in messages[9002]
        assert other_admin.telegram_chat_id == 9002

        tg_outbox.clear()
        with django_capture_on_commit_callbacks(execute=True):
            auth_client(shop_admin).post(
                "/api/v1/orders/",
                {
                    "customer_id": str(customer.id),
                    "items": [{"product_id": str(product.id), "quantity": "1"}],
                },
                format="json",
                HTTP_IDEMPOTENCY_KEY=str(uuid.uuid4()),
            )
        # The admin's own order too: the receipt is what they deliver from.
        assert sorted(payload["chat_id"] for payload in sent(tg_outbox)) == [9001, 9002]
        assert len(sent(tg_outbox, "sendDocument")) == 2

    def test_names_are_html_escaped(self, shop, shop_admin, tg_outbox):
        from apps.telegram_bot.tasks import notify_new_order

        shop_admin.telegram_chat_id = 9001
        shop_admin.save()
        customer = CustomerFactory(shop=shop, name="<b>Hack</b>")
        agent = AgentFactory(shop=shop)
        order = Order.objects.create(
            shop=shop, number=1, customer=customer, created_by=agent, source="agent",
            total=D("1"), paid_amount=0, debt_amount=D("1"), previous_balance=0, new_balance=0,
        )  # fmt: skip
        notify_new_order(str(order.id))
        assert "&lt;b&gt;Hack&lt;/b&gt;" in sent(tg_outbox)[0]["text"]

    def test_blocked_bot_unlinks_the_chat(self, shop_admin, monkeypatch):
        from apps.telegram_bot import bot_api

        shop_admin.telegram_chat_id = 9001
        shop_admin.save()

        def refuse(method, payload, timeout):
            raise bot_api.TelegramError(403, "Forbidden: bot was blocked by the user")

        monkeypatch.setattr("apps.telegram_bot.bot_api._post", refuse)
        send_message(9001, "salom")
        shop_admin.refresh_from_db()
        assert shop_admin.telegram_chat_id is None

    def test_rate_limit_is_retried_after_the_given_delay(self, monkeypatch):
        from apps.telegram_bot import bot_api

        def busy(method, payload, timeout):
            raise bot_api.TelegramError(429, "Too Many Requests", retry_after=7)

        monkeypatch.setattr("apps.telegram_bot.bot_api._post", busy)
        captured = {}

        def fake_retry(*args, **kwargs):
            captured.update(kwargs)
            raise RuntimeError("retry")

        monkeypatch.setattr(send_message, "retry", fake_retry)
        with pytest.raises(RuntimeError):
            send_message(1, "x")
        assert captured["countdown"] == 8

    def test_subscription_reminders(self, shop, shop_admin, tg_outbox):
        from apps.analytics.pipeline import TASHKENT

        shop_admin.telegram_chat_id = 9001
        shop_admin.save()
        now = timezone.localtime(timezone.now(), TASHKENT)
        shop.plan_expires_at = (now + timedelta(days=3)).replace(hour=12)
        shop.save()
        assert subscription_reminders() == 1
        assert "3 kundan" in sent(tg_outbox)[0]["text"]
        assert subscription_reminders() == 0  # once per day

    def test_bot_not_configured(self, settings):
        from apps.telegram_bot.bot_api import TelegramError, call

        settings.TELEGRAM_BOT_TOKEN = ""
        with pytest.raises(TelegramError):
            call("getMe")
