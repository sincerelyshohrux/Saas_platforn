import json
from decimal import Decimal as D
from types import SimpleNamespace as NS

import pytest
from django.utils import timezone

from apps.analytics.models import DailyShopStat
from apps.assistant import providers, tools
from apps.catalog.tests.factories import ProductFactory
from apps.core.dates import TASHKENT
from apps.customers.models import Customer
from apps.customers.tests.factories import CustomerFactory
from apps.orders.tests.test_orders import order_data, post, stocked

pytestmark = pytest.mark.django_db

BASE = "/api/v1/shop/assistant/"


def quick(client, intent):
    return client.post(f"{BASE}quick/", {"intent": intent}, format="json")


def set_balance(customer, amount):
    # Tests only: balance is normally moved by debts.services.add_debt_entry.
    Customer.objects.filter(pk=customer.pk).update(balance=D(amount))


class TestState:
    def test_off_by_default(self, auth_client, shop_admin):
        body = auth_client(shop_admin).get(BASE).json()
        assert body["configured"] is False
        assert body["intents"] == list(tools.QUICK_INTENTS)

    def test_only_shop_admin(self, auth_client, agent, super_admin):
        assert auth_client(agent).get(BASE).status_code == 403
        assert auth_client(super_admin).get(BASE).status_code == 403


class TestAsk:
    def test_free_text_not_configured(self, auth_client, shop_admin):
        response = auth_client(shop_admin).post(f"{BASE}ask/", {"question": "Kim ko'p qarz?"}, format="json")
        assert response.status_code == 503
        assert response.json()["code"] == "assistant_not_configured"

    def test_key_without_known_provider_stays_off(self, settings):
        settings.ASSISTANT_PROVIDER = "unknown"
        settings.ASSISTANT_API_KEY = "x"
        assert providers.get_provider() is None

    def test_registered_provider_answers_with_callers_shop(
        self, auth_client, shop_admin, settings, monkeypatch
    ):
        seen = {}

        class Fake:
            def answer(self, *, shop_id, question, language, history=None):
                seen.update(shop_id=shop_id, question=question)
                return "javob"

        monkeypatch.setitem(providers.PROVIDERS, "fake", Fake)
        settings.ASSISTANT_PROVIDER = "fake"
        settings.ASSISTANT_API_KEY = "test"
        client = auth_client(shop_admin)
        assert client.get(BASE).json()["configured"] is True
        response = client.post(f"{BASE}ask/", {"question": "  savol  "}, format="json")
        assert response.json() == {"answer": "javob"}
        assert seen == {"shop_id": shop_admin.shop_id, "question": "savol"}


class TestQuick:
    def test_unknown_intent_rejected(self, auth_client, shop_admin):
        assert quick(auth_client(shop_admin), "delete_everything").status_code == 400

    def test_debtors_are_shop_scoped(self, auth_client, shop_admin, other_shop):
        shop = shop_admin.shop
        set_balance(CustomerFactory(shop=shop, name="Anvar"), "500000")
        set_balance(CustomerFactory(shop=shop, name="Bobur"), "120000.50")
        set_balance(CustomerFactory(shop=shop, name="Avans"), "-30000")
        set_balance(CustomerFactory(shop=other_shop, name="Begona"), "9999999")
        data = quick(auth_client(shop_admin), "top_debtors").json()["data"]
        assert data["count"] == 2 and data["total"] == "620000.50"
        assert [row["name"] for row in data["items"]] == ["Anvar", "Bobur"]
        assert data["items"][0]["balance"] == "500000.00"  # money stays a string, never a float

    def test_low_stock(self, auth_client, shop_admin, other_shop):
        shop = shop_admin.shop
        stocked(shop, qty="3", code="L1", name="Kam", min_stock=D("5"))
        stocked(shop, qty="50", code="OK", name="Yetarli", min_stock=D("5"))
        ProductFactory(shop=shop, code="Z1", name="Tugagan")
        ProductFactory(shop=shop, code="X1", name="Arxiv", is_active=False)
        ProductFactory(shop=other_shop, code="O1", name="Begona")
        data = quick(auth_client(shop_admin), "low_stock").json()["data"]
        assert {row["name"] for row in data["items"]} == {"Kam", "Tugagan"}
        assert data["count"] == 2

    def test_orders_today_and_agents(self, auth_client, shop_admin, agent):
        shop = shop_admin.shop
        customer = CustomerFactory(shop=shop)
        book = stocked(shop, price=D("10000"))
        assert (
            post(auth_client(shop_admin), order_data(customer, [(book, 2)], paid="5000")).status_code == 201
        )
        assert post(auth_client(agent), order_data(customer, [(book, 1)])).status_code == 201
        client = auth_client(shop_admin)
        today = quick(client, "orders_today").json()["data"]
        assert today["count"] == 2 and today["total"] == "30000.00" and today["paid"] == "5000.00"
        assert today["by_status"]["new"] == 2 and today["by_status"]["cancelled"] == 0
        agents = quick(client, "agent_stats").json()["data"]["items"]
        assert [(row["agent_id"], row["count"], row["total"]) for row in agents] == [
            (str(agent.id), 1, "10000.00")
        ]

    def test_sales_summary_reads_daily_stats(self, auth_client, shop_admin):
        day = timezone.localdate(timezone=TASHKENT)
        DailyShopStat.objects.create(
            shop=shop_admin.shop,
            date=day,
            orders_count=4,
            revenue=D("200000"),
            cost=D("150000"),
            profit=D("50000"),
        )
        data = quick(auth_client(shop_admin), "sales_summary").json()["data"]
        assert data["orders_count"] == 4 and data["revenue"] == "200000.00" and data["profit"] == "50000.00"
        assert data["average_order"] == "50000.00"

    def test_every_quick_intent_answers(self, auth_client, shop_admin):
        client = auth_client(shop_admin)
        for intent in tools.QUICK_INTENTS:
            response = quick(client, intent)
            assert response.status_code == 200, intent
            assert response.json()["intent"] == intent


class TestCustomerLookup:
    def test_by_name_or_phone_within_shop(self, auth_client, shop_admin, other_shop):
        mine = CustomerFactory(shop=shop_admin.shop, name="Dilshod market", phone="+998901234567")
        set_balance(mine, "75000")
        CustomerFactory(shop=other_shop, name="Dilshod begona", phone="+998901234567")
        client = auth_client(shop_admin)
        by_name = client.post(f"{BASE}customer/", {"query": "dilshod"}, format="json").json()["data"]["items"]
        by_phone = client.post(f"{BASE}customer/", {"query": "90 123 45"}, format="json").json()["data"][
            "items"
        ]
        assert [row["name"] for row in by_name] == ["Dilshod market"] == [row["name"] for row in by_phone]
        assert by_name[0]["balance"] == "75000.00"

    @pytest.mark.parametrize("typed", ["G'ayrat", "G‘ayrat", "gʻAYRAT", "G`ayrat"])
    def test_any_apostrophe_form_matches(self, shop_admin, typed):
        CustomerFactory(shop=shop_admin.shop, name="Gʻayrat Oʻzbekov")
        CustomerFactory(shop=shop_admin.shop, name="G.ayrat (regex emas)")
        names = [row["name"] for row in tools.customer_balance(shop_admin.shop_id, typed)["items"]]
        assert names == ["Gʻayrat Oʻzbekov"]

    def test_tool_ignores_injected_shop_argument(self, shop_admin, other_shop):
        CustomerFactory(shop=other_shop, name="Begona")
        result = tools.run_tool(
            shop_admin.shop_id, "customer_balance", {"query": "Begona", "shop_id": other_shop.id}
        )
        assert result["items"] == []


def test_tool_output_is_plain_json(shop_admin):
    import json

    CustomerFactory(shop=shop_admin.shop, name="Anvar")
    for name in tools.TOOLS:
        json.dumps(tools.run_tool(shop_admin.shop_id, name, {"query": "Anvar"}))  # what an LLM would receive


def block(kind, **fields):
    return NS(type=kind, **fields)


def reply(stop, *blocks):
    return NS(stop_reason=stop, content=list(blocks), usage=NS(input_tokens=10, output_tokens=5))


class FakeClaude:
    """Stands in for anthropic.Anthropic: returns queued responses and records every request."""

    def __init__(self, *responses):
        self.responses = list(responses)
        self.calls = []
        self.messages = NS(create=self._create)
        self.beta = NS(messages=NS(create=self._create))

    def _create(self, **params):
        self.calls.append(params)
        return self.responses.pop(0)


def tool_results(params):
    return [item for item in params["messages"][-1]["content"] if item.get("type") == "tool_result"]


class TestClaudeProvider:
    def test_tool_loop_reads_only_callers_shop(self, shop_admin, other_shop, settings):
        settings.ASSISTANT_MODEL = "claude-opus-5-5"
        set_balance(CustomerFactory(shop=shop_admin.shop, name="Alijon"), "150000")
        set_balance(CustomerFactory(shop=other_shop, name="Begona"), "999000")
        client = FakeClaude(
            reply(
                "tool_use",
                block("tool_use", id="t1", name="top_debtors", input={"limit": 3, "shop_id": "x"}),
            ),
            reply("end_turn", block("text", text="Alijon 150 000 so'm qarz.")),
        )
        answer = providers.AnthropicProvider(client=client).answer(
            shop_id=shop_admin.shop_id, question="Kim qarz?", language="uz"
        )
        assert answer == "Alijon 150 000 so'm qarz."
        first, second = client.calls
        assert first["model"] == "claude-opus-5-5"
        assert first["fallbacks"] == "default"
        assert {tool["name"] for tool in first["tools"]} == set(tools.TOOLS)
        assert "Uzbek" in first["system"]
        [result] = tool_results(second)
        data = json.loads(result["content"])
        assert [item["name"] for item in data["items"]] == ["Alijon"]
        assert "is_error" not in result

    def test_model_without_fallback_uses_plain_endpoint(self, shop_admin, settings):
        settings.ASSISTANT_MODEL = "claude-haiku-5-5"
        client = FakeClaude(reply("end_turn", block("text", text="ok")))
        client.beta = None  # would fail if the beta endpoint were used
        provider = providers.AnthropicProvider(client=client)
        assert provider.answer(shop_id=shop_admin.shop_id, question="salom", language="ru") == "ok"
        assert "fallbacks" not in client.calls[0]
        assert "Russian" in client.calls[0]["system"]

    def test_bad_tool_arguments_come_back_as_error(self, shop_admin):
        client = FakeClaude(
            reply(
                "tool_use",
                block("tool_use", id="a", name="sales_summary", input={"month": "o'tgan oy"}),
                block("tool_use", id="b", name="drop_tables", input={}),
            ),
            reply("end_turn", block("text", text="Oyni YYYY-MM ko'rinishida yozing.")),
        )
        provider = providers.AnthropicProvider(client=client)
        provider.answer(shop_id=shop_admin.shop_id, question="savdo?", language="uz")
        results = tool_results(client.calls[1])
        assert [item["tool_use_id"] for item in results] == ["a", "b"]
        assert all(item["is_error"] for item in results)

    def test_refusal_and_endless_tools_give_a_polite_answer(self, shop_admin):
        refusal = FakeClaude(reply("refusal"))
        provider = providers.AnthropicProvider(client=refusal)
        text = provider.answer(shop_id=shop_admin.shop_id, question="?", language="en")
        assert text == providers.FALLBACK_TEXT["en"]
        looping = FakeClaude(
            *[
                reply("tool_use", block("tool_use", id=str(i), name="orders_today", input={}))
                for i in range(providers.MAX_TOOL_ROUNDS + 1)
            ]
        )
        provider = providers.AnthropicProvider(client=looping)
        assert (
            provider.answer(shop_id=shop_admin.shop_id, question="?", language="uz")
            == (providers.FALLBACK_TEXT["uz"])
        )
        assert len(looping.calls) == providers.MAX_TOOL_ROUNDS + 1

    def test_history_is_trimmed_and_starts_with_user(self):
        history = [{"role": "assistant", "content": "eski"}] + [
            {"role": role, "content": f"{role}{i}"} for i in range(4) for role in ("user", "assistant")
        ]
        turns = providers.history_messages(history)
        assert len(turns) <= providers.MAX_HISTORY
        assert turns[0]["role"] == "user"
        assert turns[-1] == {"role": "assistant", "content": "assistant3"}

    def test_anthropic_needs_a_key(self, settings):
        settings.ASSISTANT_PROVIDER = "anthropic"
        settings.ASSISTANT_API_KEY = ""
        assert providers.get_provider() is None


class TestOllamaProvider:
    def test_tool_loop(self, shop_admin, other_shop, settings):
        settings.ASSISTANT_OLLAMA_MODEL = "qwen3:14b"
        ProductFactory(shop=shop_admin.shop, name="Un", stock=D("0"))
        ProductFactory(shop=other_shop, name="Yog'", stock=D("0"))
        sent = []
        replies = [
            {"message": {"tool_calls": [{"function": {"name": "low_stock", "arguments": {}}}]}},
            {"message": {"content": "Un tugagan."}},
        ]

        def post(payload):
            sent.append(json.loads(json.dumps(payload)))
            return replies.pop(0)

        provider = providers.OllamaProvider(post=post)
        answer = provider.answer(shop_id=shop_admin.shop_id, question="Nima tugayapti?", language="uz")
        assert answer == "Un tugagan."
        assert sent[0]["model"] == "qwen3:14b"
        assert sent[0]["messages"][0]["role"] == "system"
        assert {tool["function"]["name"] for tool in sent[0]["tools"]} == set(tools.TOOLS)
        tool_message = sent[1]["messages"][-1]
        assert tool_message["role"] == "tool"
        assert [item["name"] for item in json.loads(tool_message["content"])["items"]] == ["Un"]

    def test_works_without_a_key(self, auth_client, shop_admin, settings):
        settings.ASSISTANT_PROVIDER = "ollama"
        settings.ASSISTANT_API_KEY = ""
        assert auth_client(shop_admin).get(BASE).json()["configured"] is True

    def test_unreachable_server_answers_503(self, auth_client, shop_admin, settings):
        settings.ASSISTANT_PROVIDER = "ollama"
        settings.ASSISTANT_OLLAMA_URL = "http://127.0.0.1:9"
        response = auth_client(shop_admin).post(f"{BASE}ask/", {"question": "salom"}, format="json")
        assert response.status_code == 503
        assert response.json()["code"] == "assistant_unavailable"


def test_ask_passes_history(auth_client, shop_admin, settings, monkeypatch):
    seen = {}

    class Fake:
        def answer(self, *, shop_id, question, language, history=None):
            seen["history"] = history
            return "ok"

    monkeypatch.setitem(providers.PROVIDERS, "fake", Fake)
    settings.ASSISTANT_PROVIDER = "fake"
    settings.ASSISTANT_API_KEY = "test"
    history = [{"role": "user", "content": "Kim qarz?"}, {"role": "assistant", "content": "Alijon."}]
    response = auth_client(shop_admin).post(
        f"{BASE}ask/", {"question": "Telefoni?", "history": history}, format="json"
    )
    assert response.status_code == 200
    assert seen["history"] == history
    too_long = auth_client(shop_admin).post(
        f"{BASE}ask/", {"question": "x?", "history": history * 4}, format="json"
    )
    assert too_long.status_code == 400
