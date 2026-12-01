from datetime import timedelta

import pytest
from django.core.cache import cache
from django.utils import timezone

from apps.audit.models import AuditLog
from apps.leads.models import Lead, LeadStatus
from apps.leads.notify import lead_text
from apps.shops.models import PlatformPricing
from apps.telegram_bot.models import TelegramChat

pytestmark = pytest.mark.django_db

URL = "/api/v1/leads/"
ADMIN = "/api/v1/admin/leads/"


def form(**patch):
    return {
        "name": "  Aziz Karimov ",
        "phone": "90 123 45 67",
        "business_type": "trade",
        "business_name": "Baraka Savdo",
        "message": "Ulgurji do'kon, 3 ta agent",
        "source": "instagram",
        "language": "ru",
        **patch,
    }


def sent(outbox):
    return [payload for method, payload in outbox if method == "sendMessage"]


@pytest.fixture
def owner(super_admin):
    super_admin.telegram_chat_id = 7070
    super_admin.language = "uz"
    super_admin.save()
    return super_admin


def make_lead(**fields):
    defaults = {"name": "Lola", "phone": "+998911112233", "business_type": "cafe"}
    return Lead.objects.create(**{**defaults, **fields})


class TestPublicForm:
    def test_saves_a_normalized_lead_without_signing_in(self, api_client):
        response = api_client.post(URL, form(), format="json")
        assert response.status_code == 201
        assert response.json() == {"ok": True}  # nothing about the stored lead leaks out
        lead = Lead.objects.get()
        assert lead.name == "Aziz Karimov" and lead.phone == "+998901234567"
        assert (lead.business_type, lead.source, lead.language) == ("trade", "instagram", "ru")
        assert lead.status == LeadStatus.NEW and lead.contacted_at is None
        assert str(lead) == "Aziz Karimov +998901234567"

    def test_optional_fields_have_defaults(self, api_client):
        body = {"name": "Lola", "phone": "+998 91 111 22 33", "business_type": "salon"}
        assert api_client.post(URL, body, format="json").status_code == 201
        lead = Lead.objects.get()
        assert (lead.source, lead.language, lead.business_name, lead.message) == ("site", "uz", "", "")

    def test_a_stale_session_header_does_not_block_the_form(self, api_client):
        api_client.credentials(HTTP_AUTHORIZATION="Bearer not-a-token")
        assert api_client.post(URL, form(), format="json").status_code == 201

    @pytest.mark.parametrize(
        ("patch", "field"),
        [
            ({"name": "A"}, "name"),
            ({"phone": "123"}, "phone"),
            ({"phone": "+7 999 123 45 67"}, "phone"),
            ({"business_type": "bank"}, "business_type"),
            ({"source": "tiktok"}, "source"),
            ({"language": "de"}, "language"),
            ({"message": "x" * 501}, "message"),
        ],
    )
    def test_rejects_bad_input(self, api_client, patch, field):
        response = api_client.post(URL, form(**patch), format="json")
        assert response.status_code == 400
        assert response.json()["code"] == "validation_error"
        assert field in response.json()["fields"]
        assert not Lead.objects.exists()

    def test_honeypot_is_accepted_and_dropped(
        self, api_client, owner, tg_outbox, django_capture_on_commit_callbacks
    ):
        with django_capture_on_commit_callbacks(execute=True):
            response = api_client.post(URL, form(website="http://spam.example"), format="json")
        assert response.status_code == 201
        assert not Lead.objects.exists() and sent(tg_outbox) == []

    def test_per_ip_limit(self, api_client):
        for i in range(10):
            phone = f"+99890{i:07d}"
            assert api_client.post(URL, form(phone=phone), format="json").status_code == 201
        response = api_client.post(URL, form(phone="+998935555555"), format="json")
        assert response.status_code == 429
        assert Lead.objects.count() == 10


class TestDuplicates:
    def test_same_phone_refreshes_the_open_lead_and_alerts_once(
        self, api_client, owner, tg_outbox, django_capture_on_commit_callbacks
    ):
        with django_capture_on_commit_callbacks(execute=True):
            api_client.post(URL, form(), format="json")
            api_client.post(URL, form(message="Qo'ng'iroq qiling", business_name=""), format="json")
        lead = Lead.objects.get()
        assert lead.message == "Qo'ng'iroq qiling"
        assert lead.business_name == "Baraka Savdo"  # an empty field never wipes what was given before
        assert len(sent(tg_outbox)) == 1

    def test_identical_repeat_changes_nothing(self, api_client):
        api_client.post(URL, form(), format="json")
        before = Lead.objects.get()
        assert api_client.post(URL, form(), format="json").status_code == 201
        after = Lead.objects.get()
        assert after.message == before.message and after.updated_at >= before.updated_at

    def test_old_or_closed_lead_starts_a_new_one(self, api_client):
        old = make_lead(phone="+998901234567")
        Lead.objects.filter(pk=old.pk).update(created_at=timezone.now() - timedelta(days=8))
        make_lead(phone="+998901234567", status=LeadStatus.WON)
        api_client.post(URL, form(), format="json")
        assert Lead.objects.filter(phone="+998901234567").count() == 3


class TestOwnerAlert:
    def test_owner_gets_the_lead_in_their_chat_language(
        self, api_client, owner, tg_outbox, django_capture_on_commit_callbacks
    ):
        TelegramChat.objects.create(chat_id=7070, language="ru")
        with django_capture_on_commit_callbacks(execute=True):
            api_client.post(URL, form(name="Ali <b>bold</b>"), format="json")
        (message,) = sent(tg_outbox)
        assert message["chat_id"] == 7070
        body = message["text"]
        assert "Новая заявка" in body and "Торговля, опт · Baraka Savdo" in body
        assert "Ali &lt;b&gt;bold&lt;/b&gt;" in body and "+998901234567" in body
        assert "Источник: Instagram" in body and "💬 Ulgurji do&#x27;kon, 3 ta agent" in body

    def test_profile_language_is_used_without_a_chat_choice(
        self, api_client, owner, tg_outbox, django_capture_on_commit_callbacks
    ):
        with django_capture_on_commit_callbacks(execute=True):
            api_client.post(URL, form(business_name="", message=""), format="json")
        body = sent(tg_outbox)[0]["text"]
        assert "Yangi ariza" in body and "Biznes: Savdo, ulgurji\n" in body and "💬" not in body

    def test_only_active_owners_with_telegram(
        self, api_client, owner, shop_admin, tg_outbox, django_capture_on_commit_callbacks
    ):
        from apps.accounts.tests.factories import SuperAdminFactory

        SuperAdminFactory(telegram_chat_id=8080, is_active=False)
        SuperAdminFactory()  # no Telegram linked
        shop_admin.telegram_chat_id = 9090
        shop_admin.save()
        with django_capture_on_commit_callbacks(execute=True):
            api_client.post(URL, form(), format="json")
        assert [m["chat_id"] for m in sent(tg_outbox)] == [7070]

    def test_paused_bot_sends_nothing_but_keeps_the_lead(
        self, api_client, owner, tg_outbox, django_capture_on_commit_callbacks
    ):
        row = PlatformPricing.current()
        row.telegram_bot_enabled = False
        row.save()
        cache.clear()
        with django_capture_on_commit_callbacks(execute=True):
            api_client.post(URL, form(), format="json")
        assert Lead.objects.count() == 1 and sent(tg_outbox) == []

    def test_unknown_language_falls_back_to_uzbek(self):
        lead = make_lead(source="telegram", business_type="clinic")
        body = lead_text(lead, "de")
        assert "Yangi ariza" in body and "Klinika" in body and "Manba: Telegram" in body


class TestOwnerInbox:
    def test_only_the_platform_owner(self, api_client, auth_client, shop_admin):
        assert api_client.get(ADMIN).status_code == 401
        assert auth_client(shop_admin).get(ADMIN).status_code == 403
        assert auth_client(shop_admin).get(f"{ADMIN}summary/").status_code == 403

    def test_list_filters(self, auth_client, super_admin):
        new = make_lead(name="Yangi")
        won = make_lead(name="Yutilgan", status=LeadStatus.WON)
        client = auth_client(super_admin)

        def ids(query=""):
            return [row["id"] for row in client.get(f"{ADMIN}{query}").json()["results"]]

        assert ids() == [str(new.id)]  # default: new leads only
        assert ids("?status=won") == [str(won.id)]
        assert ids("?status=all") == [str(won.id), str(new.id)]  # newest first
        assert ids("?status=bogus") == [str(new.id)]

    def test_search_by_name_business_and_phone(self, auth_client, super_admin):
        a = make_lead(name="Aziz", phone="+998901234567", business_name="Baraka")
        b = make_lead(name="Lola", phone="+998935550011")
        client = auth_client(super_admin)

        def ids(term):
            response = client.get(ADMIN, {"status": "all", "search": term})
            return {row["id"] for row in response.json()["results"]}

        assert ids("aziz") == {str(a.id)}
        assert ids("bara") == {str(a.id)}
        assert ids("93 555") == {str(b.id)}
        assert ids("12") == set()  # too few digits to search phones
        assert ids("  ") == {str(a.id), str(b.id)}

    def test_retrieve(self, auth_client, super_admin):
        lead = make_lead(message="Salom")
        body = auth_client(super_admin).get(f"{ADMIN}{lead.id}/").json()
        assert body["message"] == "Salom" and body["handled_by_name"] == "" and body["contacted_at"] is None

    def test_status_change_marks_contact_and_is_audited(self, auth_client, super_admin):
        super_admin.full_name = "Shohrux"
        super_admin.save()
        lead = make_lead()
        client = auth_client(super_admin)
        response = client.patch(
            f"{ADMIN}{lead.id}/", {"status": "contacted", "note": "Ertaga demo"}, format="json"
        )
        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "contacted" and body["note"] == "Ertaga demo"
        assert body["handled_by_name"] == "Shohrux" and body["contacted_at"] is not None
        first_contact = body["contacted_at"]
        log = AuditLog.objects.get(action="lead.updated")
        assert log.old == {"status": "new", "note": ""} and log.new["status"] == "contacted"
        assert log.object_id == str(lead.id)

        body = client.patch(f"{ADMIN}{lead.id}/", {"status": "won"}, format="json").json()
        assert body["status"] == "won" and body["contacted_at"] == first_contact

    def test_handler_without_full_name_shows_username(self, auth_client, super_admin):
        super_admin.full_name = ""
        super_admin.save()
        lead = make_lead()
        body = auth_client(super_admin).patch(f"{ADMIN}{lead.id}/", {"status": "lost"}, format="json").json()
        assert body["handled_by_name"] == super_admin.username

    def test_note_on_a_new_lead_keeps_it_new(self, auth_client, super_admin):
        lead = make_lead()
        body = (
            auth_client(super_admin).patch(f"{ADMIN}{lead.id}/", {"note": "Band edi"}, format="json").json()
        )
        assert body["status"] == "new" and body["contacted_at"] is None and body["note"] == "Band edi"

    def test_no_change_writes_no_audit(self, auth_client, super_admin):
        lead = make_lead()
        response = auth_client(super_admin).patch(f"{ADMIN}{lead.id}/", {"status": "new"}, format="json")
        assert response.status_code == 200
        assert not AuditLog.objects.filter(action="lead.updated").exists()

    def test_bad_update(self, auth_client, super_admin):
        lead = make_lead()
        client = auth_client(super_admin)
        assert client.patch(f"{ADMIN}{lead.id}/", {"status": "done"}, format="json").status_code == 400
        assert client.patch(f"{ADMIN}{lead.id}/", {"note": "x" * 501}, format="json").status_code == 400
        assert client.put(f"{ADMIN}{lead.id}/", {"status": "won"}, format="json").status_code == 405
        assert client.delete(f"{ADMIN}{lead.id}/").status_code == 405

    def test_summary(self, auth_client, super_admin):
        make_lead()
        make_lead()
        make_lead(status=LeadStatus.WON)
        body = auth_client(super_admin).get(f"{ADMIN}summary/").json()
        assert body == {"new": 2, "contacted": 0, "won": 1, "lost": 0, "all": 3}


class TestInstagramLeads:
    def test_search_by_username_and_alert_link(self, auth_client, super_admin):
        lead = make_lead(phone="", instagram_username="aziz.shop", name="@aziz.shop", source="instagram")
        client = auth_client(super_admin)
        found = client.get(ADMIN, {"search": "@aziz"}).json()["results"]
        assert [row["id"] for row in found] == [str(lead.id)]
        assert found[0]["phone"] == "" and found[0]["instagram_username"] == "aziz.shop"
        assert "instagram.com/aziz.shop" in lead_text(lead, "uz")
        assert str(lead) == "@aziz.shop @aziz.shop"

    def test_public_form_still_needs_a_phone(self, api_client):
        response = api_client.post(URL, form(phone=""), format="json")
        assert response.status_code == 400 and "phone" in response.json()["fields"]
