from decimal import Decimal as D

import pytest

from apps.assistant import order_draft, providers
from apps.catalog.tests.factories import ProductFactory
from apps.customers.tests.factories import CustomerFactory
from apps.orders.models import Order

pytestmark = pytest.mark.django_db

URL = "/api/v1/shop/assistant/order-draft/"


class FakeExtractor:
    """A provider whose model 'reads' the note as the test says; records what it was asked."""

    parsed: dict = {}
    seen: dict = {}

    def answer(self, **kwargs):  # pragma: no cover - not used here
        return ""

    def extract(self, *, system, text, schema):
        FakeExtractor.seen = {"system": system, "text": text, "schema": schema}
        return FakeExtractor.parsed


@pytest.fixture
def fake_model(settings, monkeypatch):
    monkeypatch.setitem(providers.PROVIDERS, "fake", FakeExtractor)
    settings.ASSISTANT_PROVIDER = "fake"
    settings.ASSISTANT_API_KEY = "test"
    return FakeExtractor


def note(customer="", items=(), payment="unknown", paid=0):
    return {
        "customer": customer,
        "items": [{"product": name, "quantity": qty} for name, qty in items],
        "payment": payment,
        "paid_amount": paid,
    }


class TestEndpoint:
    def test_off_without_model(self, auth_client, agent):
        client = auth_client(agent)
        assert client.get(URL).json() == {"configured": False}
        response = client.post(URL, {"text": "Alijonga 2 ta un"}, format="json")
        assert response.status_code == 503
        assert response.json()["code"] == "assistant_not_configured"

    def test_agent_gets_matched_draft_and_nothing_is_written(
        self, auth_client, agent, other_shop, fake_model
    ):
        shop = agent.shop
        alijon = CustomerFactory(shop=shop, name="Alijon Karimov")
        CustomerFactory(shop=other_shop, name="Alijon Begonayev")
        un = ProductFactory(shop=shop, name="Un 1-nav 50 kg", price=D("420000"))
        yog = ProductFactory(shop=shop, name="Yogʻ Oltin 5 l")
        ProductFactory(shop=other_shop, name="Un oliy nav")
        orders_before = Order.objects.count()
        fake_model.parsed = note("Alijon", [("un", 10), ("yog'", 5)], "credit")

        client = auth_client(agent)
        assert client.get(URL).json() == {"configured": True}
        response = client.post(URL, {"text": "Alijonga 10 qop un, 5 ta yog', nasiyaga"}, format="json")

        assert response.status_code == 200
        body = response.json()
        assert body["customer"]["match"]["id"] == str(alijon.id)
        assert [c["name"] for c in body["customer"]["candidates"]] == ["Alijon Karimov"]
        assert [(i["match"]["id"], i["quantity"]) for i in body["items"]] == [
            (str(un.id), "10"),
            (str(yog.id), "5"),
        ]
        assert body["items"][0]["match"]["price"] == "420000.00"
        assert body["payment"] == "credit"
        assert body["paid_amount"] == "0.00"
        assert fake_model.seen["text"] == "Alijonga 10 qop un, 5 ta yog', nasiyaga"
        assert fake_model.seen["schema"] is order_draft.SCHEMA
        assert Order.objects.count() == orders_before
        # Agents never see customer balances (as in their customer list).
        assert "balance" not in body["customer"]["match"]
        assert all("balance" not in row for row in body["customer"]["candidates"])

    def test_admin_draft_shows_balance(self, auth_client, shop_admin, fake_model):
        CustomerFactory(shop=shop_admin.shop, name="Alijon Karimov", balance=D("50000"))
        fake_model.parsed = note("Alijon")
        body = auth_client(shop_admin).post(URL, {"text": "Alijonga"}, format="json").json()
        assert body["customer"]["match"]["balance"] == "50000.00"

    def test_non_finite_numbers_are_dropped(self):
        assert order_draft._quantity(float("nan")) is None
        assert order_draft._quantity(float("inf")) is None
        assert order_draft._money(float("nan")) == "0.00"

    def test_only_shop_staff(self, auth_client, super_admin, fake_model):
        assert auth_client(super_admin).post(URL, {"text": "2 ta un"}, format="json").status_code == 403

    def test_model_failure_is_503(self, auth_client, shop_admin, fake_model, monkeypatch):
        def broken(self, **kwargs):
            raise providers.ProviderError("down")

        monkeypatch.setattr(FakeExtractor, "extract", broken)
        response = auth_client(shop_admin).post(URL, {"text": "2 ta un"}, format="json")
        assert response.status_code == 503
        assert response.json()["code"] == "assistant_unavailable"


class TestMatching:
    def test_ambiguous_product_gives_candidates_not_a_guess(self, shop_admin):
        shop_id = shop_admin.shop_id
        ProductFactory(shop_id=shop_id, name="Shakar oq")
        ProductFactory(shop_id=shop_id, name="Shakar qizil")
        match, candidates = order_draft.find_products(shop_id, "shakar")
        assert match is None
        assert {row["name"] for row in candidates} == {"Shakar oq", "Shakar qizil"}

    def test_word_start_beats_inner_text(self, shop_admin):
        shop_id = shop_admin.shop_id
        un = ProductFactory(shop_id=shop_id, name="Un 1-nav")
        ProductFactory(shop_id=shop_id, name="Sabun Duru")
        match, candidates = order_draft.find_products(shop_id, "un")
        assert match["id"] == un.id
        assert candidates[0]["id"] == un.id

    def test_code_and_inactive(self, shop_admin):
        shop_id = shop_admin.shop_id
        cola = ProductFactory(shop_id=shop_id, code="CC15", name="Coca-Cola 1.5 l")
        ProductFactory(shop_id=shop_id, name="Coca-Cola 1 l", is_active=False)
        assert order_draft.find_products(shop_id, "cc15")[0]["id"] == cola.id
        assert order_draft.find_products(shop_id, "coca-cola")[0]["id"] == cola.id

    def test_words_in_any_order_and_unknown(self, shop_admin):
        shop_id = shop_admin.shop_id
        rice = ProductFactory(shop_id=shop_id, name="Guruch Lazer 25 kg")
        assert order_draft.find_products(shop_id, "lazer guruch")[0]["id"] == rice.id
        assert order_draft.find_products(shop_id, "televizor") == (None, [])

    def test_customer_by_phone(self, shop_admin):
        customer = CustomerFactory(shop=shop_admin.shop, name="Baraka do'koni", phone="+998901112233")
        assert order_draft.find_customer(shop_admin.shop_id, "1112233")[0]["id"] == customer.id

    def test_bad_values_are_cleaned(self, shop_admin):
        ProductFactory(shop_id=shop_admin.shop_id, name="Tuz")
        parsed = {
            "customer": None,
            "items": [{"product": "tuz", "quantity": -3}, {"product": "", "quantity": 1}, "x"],
            "payment": "bitcoin",
            "paid_amount": "abc",
        }
        draft = order_draft.resolve(shop_admin.shop_id, parsed)
        assert draft["customer"] == {"query": "", "match": None, "candidates": []}
        assert [(i["query"], i["quantity"]) for i in draft["items"]] == [("tuz", None)]
        assert draft["payment"] == "unknown"
        assert draft["paid_amount"] == "0.00"

    def test_partial_payment_keeps_amount(self, shop_admin):
        draft = order_draft.resolve(shop_admin.shop_id, note(payment="partial", paid=200000))
        assert draft["paid_amount"] == "200000.00"
        draft = order_draft.resolve(shop_admin.shop_id, note(payment="cash", paid=200000))
        assert draft["paid_amount"] == "0.00"
        assert order_draft._quantity(2.5) == "2.5"


class TestProviders:
    def test_claude_uses_structured_output(self, settings):
        import json
        from types import SimpleNamespace as NS

        settings.ASSISTANT_MODEL = "claude-opus-5-5"
        calls = []

        def create(**params):
            calls.append(params)
            text = json.dumps(note("Ali", [("un", 2)], "cash"))
            return NS(stop_reason="end_turn", content=[NS(type="text", text=text)])

        client = NS(messages=NS(create=create), beta=NS(messages=NS(create=create)))
        parsed = providers.AnthropicProvider(client=client).extract(
            system="s", text="Aliga 2 un naqd", schema=order_draft.SCHEMA
        )
        assert parsed["items"] == [{"product": "un", "quantity": 2}]
        assert calls[0]["output_config"]["format"] == {"type": "json_schema", "schema": order_draft.SCHEMA}
        assert "tools" not in calls[0]

    def test_ollama_uses_format_and_rejects_non_json(self):
        sent = []

        def post(payload):
            sent.append(payload)
            return {
                "message": {
                    "content": '{"customer": "", "items": [], "payment": "unknown", "paid_amount": 0}'
                }
            }

        provider = providers.OllamaProvider(post=post)
        assert provider.extract(system="s", text="t", schema=order_draft.SCHEMA)["items"] == []
        assert sent[0]["format"] is order_draft.SCHEMA
        bad = providers.OllamaProvider(post=lambda payload: {"message": {"content": "Kechirasiz"}})
        with pytest.raises(providers.ProviderError):
            bad.extract(system="s", text="t", schema=order_draft.SCHEMA)
