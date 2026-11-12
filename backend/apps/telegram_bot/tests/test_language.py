"""Bot language picker (/start, /lang, buttons) and the customer's order receipt in Telegram."""

import itertools
from decimal import Decimal as D

import pytest

from apps.customers.tests.factories import CustomerFactory
from apps.orders.tests.test_orders import order_data, post
from apps.shops.models import Shop
from apps.telegram_bot import links
from apps.telegram_bot.handlers import handle_update
from apps.telegram_bot.language import chat_language, set_chat_language
from apps.telegram_bot.models import TelegramChat
from apps.telegram_bot.tasks import RECEIPT_LINES, receipt_text

from .test_telegram import TG_ID, message, sent, stocked, tma_login, token_from

pytestmark = pytest.mark.django_db

_ids = itertools.count(9_000_000)


def callback(data, chat_id=TG_ID, *, sender_id=None, message_id=5):
    return {
        "update_id": next(_ids),
        "callback_query": {
            "id": "cb1",
            "from": {"id": sender_id or chat_id, "is_bot": False, "username": "ali_shop"},
            "message": {"message_id": message_id, "chat": {"id": chat_id, "type": "private"}},
            "data": data,
        },
    }


def buttons(reply):
    return [button["callback_data"] for row in reply["reply_markup"]["inline_keyboard"] for button in row]


class TestPicker:
    def test_first_start_asks_for_the_language(self, tg_outbox, run_commit):
        run_commit(handle_update, message(text="/start"))
        (reply,) = sent(tg_outbox)
        assert buttons(reply) == ["lang:uz", "lang:ru", "lang:en"]
        assert "Tilni tanlang" in reply["text"] and "Choose a language" in reply["text"]

    def test_choice_is_saved_and_answered_in_that_language(self, tg_outbox, run_commit):
        run_commit(handle_update, message(text="/start"))
        run_commit(handle_update, callback("lang:ru"))
        assert chat_language(TG_ID) == "ru"
        assert sent(tg_outbox, "answerCallbackQuery")[0]["callback_query_id"] == "cb1"
        edited = sent(tg_outbox, "editMessageText")[0]
        assert edited["message_id"] == 5 and "русский" in edited["text"]
        assert "Здравствуйте" in sent(tg_outbox)[-1]["text"]

    def test_next_start_uses_the_choice_without_asking(self, tg_outbox, run_commit):
        set_chat_language(TG_ID, "en")
        run_commit(handle_update, message(text="/start", language_code="uz"))
        (reply,) = sent(tg_outbox)
        assert "Hello" in reply["text"] and "reply_markup" not in reply

    def test_lang_command_asks_again(self, tg_outbox, run_commit):
        set_chat_language(TG_ID, "en")
        run_commit(handle_update, message(text="/lang"))
        assert buttons(sent(tg_outbox)[0]) == ["lang:uz", "lang:ru", "lang:en"]
        run_commit(handle_update, callback("lang:uz"))
        assert chat_language(TG_ID) == "uz" and TelegramChat.objects.count() == 1

    def test_invite_opened_before_choosing_waits_for_the_choice(
        self, shop, shop_admin, tg_outbox, run_commit
    ):
        customer = CustomerFactory(shop=shop)
        url, _ = links.create_invite(customer, shop_admin)
        run_commit(handle_update, message(text=f"/start inv_{token_from(url, 'inv_')}"))
        customer.refresh_from_db()
        assert customer.telegram_id is None  # nothing happens before the language is picked
        run_commit(handle_update, callback("lang:en"))
        customer.refresh_from_db()
        assert customer.telegram_id == TG_ID
        assert "you are connected to" in sent(tg_outbox)[-1]["text"]

    @pytest.mark.parametrize("data", ["lang:de", "lang:", "other", ""])
    def test_unknown_buttons_change_nothing(self, data, tg_outbox, run_commit):
        run_commit(handle_update, callback(data))
        assert TelegramChat.objects.count() == 0 and sent(tg_outbox) == []

    def test_button_from_someone_else_is_ignored(self, tg_outbox, run_commit):
        run_commit(handle_update, callback("lang:ru", sender_id=123))
        assert TelegramChat.objects.count() == 0 and tg_outbox == []

    def test_chosen_language_wins_for_staff_alerts(
        self, shop, shop_admin, auth_client, tg_outbox, run_commit
    ):
        shop_admin.telegram_chat_id = 5550001
        shop_admin.save(update_fields=["telegram_chat_id"])
        set_chat_language(5550001, "ru")
        product = stocked(shop, qty="50")
        agent_client = auth_client(_agent(shop))
        run_commit(post, agent_client, order_data(CustomerFactory(shop=shop), [(product, 1)]))
        note = next(item for item in sent(tg_outbox) if item["chat_id"] == 5550001)
        assert "Новый заказ" in note["text"]

    def test_mini_app_session_carries_the_choice(self, api_client, shop):
        CustomerFactory(shop=shop, telegram_id=TG_ID)
        assert tma_login(api_client, shop).json()["language"] is None
        set_chat_language(TG_ID, "ru")
        assert tma_login(api_client, shop).json()["language"] == "ru"


def _agent(shop):
    from apps.accounts.tests.factories import AgentFactory

    return AgentFactory(shop=shop)


class TestReceipt:
    def order(self, auth_client, shop_admin, customer, lines, run_commit, paid="0"):
        response = run_commit(post, auth_client(shop_admin), order_data(customer, lines, paid=paid))
        assert response.status_code == 201, response.json()
        return response.json()

    def test_linked_customer_gets_text_and_pdf(self, shop, shop_admin, auth_client, tg_outbox, run_commit):
        customer = CustomerFactory(shop=shop, telegram_id=TG_ID)
        set_chat_language(TG_ID, "ru")
        product = stocked(shop, qty="50", name="Un 1-sort", price=D("10000"))
        self.order(auth_client, shop_admin, customer, [(product, 3)], run_commit, paid="10000")
        (receipt,) = [item for item in sent(tg_outbox) if item["chat_id"] == TG_ID]
        body = receipt["text"]
        assert "Чек · заказ #1" in body and "Un 1-sort" in body and "30 000" in body
        assert "Оплачено: 10 000" in body and "В долг: 20 000" in body and "Ваш общий долг" in body
        (document,) = sent(tg_outbox, "sendDocument")
        filename, content, content_type = document["files"]["document"]
        assert filename == "chek-1.pdf" and content.startswith(b"%PDF") and content_type == "application/pdf"
        assert "#1" in document["caption"]

    def test_default_language_is_uzbek_and_paid_order_shows_no_debt(
        self, shop, shop_admin, auth_client, tg_outbox, run_commit
    ):
        customer = CustomerFactory(shop=shop, telegram_id=TG_ID)
        product = stocked(shop, qty="50", price=D("5000"))
        self.order(auth_client, shop_admin, customer, [(product, 2)], run_commit, paid="10000")
        (receipt,) = [item for item in sent(tg_outbox) if item["chat_id"] == TG_ID]
        assert "Chek · buyurtma #1" in receipt["text"] and "Qarzingiz yo'q" in receipt["text"]
        assert "Nasiyaga" not in receipt["text"]

    def test_customer_without_telegram_gets_nothing(
        self, shop, shop_admin, auth_client, tg_outbox, run_commit
    ):
        product = stocked(shop, qty="50")
        self.order(auth_client, shop_admin, CustomerFactory(shop=shop), [(product, 1)], run_commit)
        assert sent(tg_outbox, "sendDocument") == []

    def test_paused_shop_sends_no_receipt(self, shop, shop_admin, auth_client, tg_outbox, run_commit):
        Shop.objects.filter(pk=shop.pk).update(telegram_enabled=False)
        customer = CustomerFactory(shop=shop, telegram_id=TG_ID)
        product = stocked(shop, qty="50")
        self.order(auth_client, shop_admin, customer, [(product, 1)], run_commit)
        assert [item for item in sent(tg_outbox) if item["chat_id"] == TG_ID] == []
        assert sent(tg_outbox, "sendDocument") == []

    def test_long_orders_are_shortened_in_the_text(
        self, shop, shop_admin, auth_client, tg_outbox, run_commit
    ):
        customer = CustomerFactory(shop=shop, telegram_id=TG_ID)
        products = [
            stocked(shop, qty="50", code=f"L{i}", name=f"Tovar {i}") for i in range(RECEIPT_LINES + 3)
        ]
        order = self.order(auth_client, shop_admin, customer, [(p, 1) for p in products], run_commit)
        from apps.orders.models import Order

        saved = Order.objects.select_related("shop").get(pk=order["id"])
        body = receipt_text(saved, list(saved.items.all()), "uz")
        assert "va yana 3 ta mahsulot" in body and len(body) < 4096

    def test_names_are_escaped(self, shop, shop_admin, auth_client, tg_outbox, run_commit):
        customer = CustomerFactory(shop=shop, telegram_id=TG_ID)
        product = stocked(shop, qty="50", name="<b>Un</b> & co")
        self.order(auth_client, shop_admin, customer, [(product, 1)], run_commit)
        (receipt,) = [item for item in sent(tg_outbox) if item["chat_id"] == TG_ID]
        assert "&lt;b&gt;Un&lt;/b&gt; &amp; co" in receipt["text"]


class TestShopReceipt:
    def test_admin_gets_receipt_with_phone_map_and_pdf_for_own_order(
        self, shop, shop_admin, auth_client, tg_outbox, run_commit
    ):
        shop_admin.telegram_chat_id = 5550002
        shop_admin.save(update_fields=["telegram_chat_id"])
        customer = CustomerFactory(
            shop=shop, phone="+998901234567", address="Yunusobod 4", latitude=D("41.35"), longitude=D("69.28")
        )
        product = stocked(shop, qty="50", name="Shakar", price=D("12000"))
        run_commit(post, auth_client(shop_admin), order_data(customer, [(product, 2)]))
        (note,) = sent(tg_outbox)
        body = note["text"]
        assert note["chat_id"] == 5550002 and "Yangi buyurtma #1" in body and "Shakar" in body
        assert "+998901234567" in body and "Yunusobod 4" in body
        assert "maps.google.com/?q=41.350000,69.280000" in body and "24 000" in body
        assert "Mijozning umumiy qarzi" in body
        assert sent(tg_outbox, "sendDocument")[0]["chat_id"] == 5550002

    def test_missing_location_is_flagged(self, shop, shop_admin, auth_client, tg_outbox, run_commit):
        shop_admin.telegram_chat_id = 5550003
        shop_admin.save(update_fields=["telegram_chat_id"])
        product = stocked(shop, qty="50")
        run_commit(post, auth_client(shop_admin), order_data(CustomerFactory(shop=shop), [(product, 1)]))
        assert "lokatsiyasi yo'q" in sent(tg_outbox)[0]["text"]
