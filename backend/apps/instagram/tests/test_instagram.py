import hashlib
import hmac
import io
import json
import urllib.error
from datetime import date, timedelta

import pytest
from django.core.cache import cache
from django.db import IntegrityError
from django.utils import timezone

from apps.instagram import graph, report, services, tasks
from apps.instagram.models import InstagramComment, InstagramSnapshot, InstagramToken
from apps.leads.models import Lead, LeadStatus
from apps.shops.models import PlatformPricing

from .conftest import ACCOUNT, SECRET

pytestmark = pytest.mark.django_db

URL = "/api/v1/instagram/webhook/"


def comment(**patch):
    value = {
        "from": {"id": "9001", "username": "aziz.shop"},
        "media": {"id": "1800", "media_product_type": "REELS"},
        "id": "c-1",
        "text": "Bot kerak!",
    }
    return {**value, **patch}


def signed_post(client, payload, secret=SECRET):
    body = json.dumps(payload).encode()
    signature = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return client.generic(
        "POST", URL, body, content_type="application/json", HTTP_X_HUB_SIGNATURE_256=signature
    )


def sent(outbox):
    return [payload for method, payload in outbox if method == "sendMessage"]


class TestGraphClient:
    def test_configuration_and_token_source(self, settings, configured):
        assert graph.is_configured() and graph.access_token() == "env-token"
        InstagramToken.objects.create(pk=1, access_token="db-token")
        assert graph.access_token() == "db-token"
        settings.INSTAGRAM_APP_SECRET = ""
        assert not graph.is_configured()

    def test_calls(self, configured, ig):
        graph.private_reply("c-1", "Salom")
        graph.reply_to_comment("c-1", "Rahmat")
        graph.account_stats()
        (m1, u1, h1, b1), (m2, u2, _, b2), (m3, u3, h3, b3) = ig
        assert (m1, u1) == ("POST", f"https://graph.instagram.com/v24.0/{ACCOUNT}/messages")
        assert b1 == {"recipient": {"comment_id": "c-1"}, "message": {"text": "Salom"}}
        assert h1["Authorization"] == "Bearer env-token" and h1["Content-Type"] == "application/json"
        assert (m2, u2, b2) == (
            "POST",
            "https://graph.instagram.com/v24.0/c-1/replies",
            {"message": "Rahmat"},
        )
        assert m3 == "GET" and b3 is None and "Content-Type" not in h3
        assert (
            u3
            == "https://graph.instagram.com/v24.0/me?fields=user_id%2Cusername%2Cfollowers_count%2Cmedia_count"
        )

    def test_refresh_stores_the_new_token(self, configured, ig):
        ig.replies["refresh_access_token"] = {"access_token": "fresh", "expires_in": 5184000}
        graph.refresh_token()
        row = InstagramToken.objects.get(pk=1)
        assert row.access_token == "fresh" and row.refreshed_at is not None
        assert (row.expires_at - row.refreshed_at) == timedelta(days=60)
        method, url, headers, body = ig[0]
        assert url.startswith("https://graph.instagram.com/refresh_access_token?grant_type=ig_refresh_token")
        assert "access_token=env-token" in url and headers == {} and body is None
        assert str(row).startswith("instagram token")

    def test_refresh_without_expiry_or_token(self, configured, ig):
        ig.replies["refresh_access_token"] = {"access_token": "fresh"}
        graph.refresh_token()
        assert InstagramToken.objects.get(pk=1).expires_at is None
        ig.replies["refresh_access_token"] = {}
        with pytest.raises(graph.InstagramError):
            graph.refresh_token()


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


class TestRawRequest:
    def call(self, monkeypatch, behaviour):
        seen = {}

        def urlopen(request, timeout, context):
            seen["request"] = request
            return behaviour()

        monkeypatch.setattr("apps.instagram.graph.urllib.request.urlopen", urlopen)
        result = graph._request("POST", "https://graph.instagram.com/x", {"A": "b"}, b"{}", timeout=5)
        return result, seen["request"]

    def test_success_and_empty_body(self, monkeypatch):
        result, request = self.call(monkeypatch, lambda: FakeResponse(b'{"id": "1"}'))
        assert result == {"id": "1"} and request.get_method() == "POST"
        result, _ = self.call(monkeypatch, lambda: FakeResponse(b""))
        assert result == {}

    def _http_error(self, body):
        def raise_it():
            raise urllib.error.HTTPError("https://x", 400, "bad", {}, io.BytesIO(body))

        return raise_it

    def test_api_error_message(self, monkeypatch):
        body = json.dumps({"error": {"message": "Invalid token", "code": 190}}).encode()
        with pytest.raises(graph.InstagramError) as exc:
            self.call(monkeypatch, self._http_error(body))
        assert exc.value.code == 400 and exc.value.message == "Invalid token"

    def test_http_error_without_json(self, monkeypatch):
        with pytest.raises(graph.InstagramError) as exc:
            self.call(monkeypatch, self._http_error(b"<html>"))
        assert exc.value.message == "http error"

    def test_network_error(self, monkeypatch):
        def offline():
            raise urllib.error.URLError("no route")

        with pytest.raises(graph.InstagramError) as exc:
            self.call(monkeypatch, offline)
        assert exc.value.code == 0 and "no route" in exc.value.message


class TestKeywords:
    @pytest.mark.parametrize(
        ("text", "expected"),
        [
            ("BOT", "BOT"),
            ("bot kerak!", "BOT"),
            ("Menga CRM kerak", "CRM"),
            ("nasiya?", "NASIYA"),
            ("robot", None),
            ("botlar zo'r", None),
            ("", None),
        ],
    )
    def test_find_keyword(self, text, expected):
        assert services.find_keyword(text) == expected

    def test_keywords_come_from_settings(self, settings):
        settings.INSTAGRAM_KEYWORDS = " info, ,narx "
        assert services.keywords() == ["INFO", "NARX"]
        assert services.find_keyword("Narx qancha?") == "NARX"

    def test_form_url(self, settings):
        assert services.form_url() == "https://karvon.test/?src=instagram#ariza"
        settings.PUBLIC_SITE_URL = ""
        settings.TELEGRAM_MINIAPP_URL = "https://app.karvon.test/tma.html"
        assert services.form_url() == "https://app.karvon.test/?src=instagram#ariza"
        settings.TELEGRAM_MINIAPP_URL = ""
        assert services.form_url() == "/?src=instagram#ariza"


class TestHandleComment:
    def test_keyword_comment_becomes_a_lead_and_is_answered(
        self, configured, ig, owner, tg_outbox, django_capture_on_commit_callbacks
    ):
        with django_capture_on_commit_callbacks(execute=True):
            stored = services.handle_comment(comment(), ACCOUNT)
        assert stored.dm_sent and stored.replied and stored.error == ""
        assert (stored.keyword, stored.media_id, stored.from_id) == ("BOT", "1800", "9001")
        assert str(stored) == "@aziz.shop: Bot kerak!"
        lead = Lead.objects.get()
        assert stored.lead == lead
        assert (lead.name, lead.phone, lead.instagram_username, lead.source) == (
            "@aziz.shop",
            "",
            "aziz.shop",
            "instagram",
        )
        assert lead.message == "Bot kerak!" and str(lead) == "@aziz.shop @aziz.shop"
        dm, reply = ig
        assert dm[3]["recipient"] == {"comment_id": "c-1"}
        assert "«BOT»" in dm[3]["message"]["text"]
        assert "https://karvon.test/?src=instagram#ariza" in dm[3]["message"]["text"]
        assert reply[1].endswith("/c-1/replies") and reply[3]["message"] in services.PUBLIC_REPLIES
        (alert,) = sent(tg_outbox)
        assert "instagram.com/aziz.shop" in alert["text"] and "Manba: Instagram" in alert["text"]

    @pytest.mark.parametrize(
        "patch",
        [
            {"text": "Zo'r video"},
            {"from": {"id": ACCOUNT, "username": "karvon_tech"}},
            {"parent_id": "c-0"},
            {"id": ""},
            {"from": {"id": "9001"}},
            {"from": None},
        ],
    )
    def test_ignored(self, configured, ig, patch):
        assert services.handle_comment(comment(**patch), ACCOUNT) is None
        assert ig == [] and not InstagramComment.objects.exists() and not Lead.objects.exists()

    def test_redelivered_webhook_is_handled_once(self, configured, ig):
        services.handle_comment(comment(), ACCOUNT)
        assert services.handle_comment(comment(), ACCOUNT) is None
        assert InstagramComment.objects.count() == 1 and len(ig) == 2

    def test_same_person_again_is_recorded_but_not_answered(
        self, configured, ig, owner, tg_outbox, django_capture_on_commit_callbacks
    ):
        with django_capture_on_commit_callbacks(execute=True):
            first = services.handle_comment(comment(), ACCOUNT)
            second = services.handle_comment(comment(id="c-2", text="CRM ham kerak"), ACCOUNT)
        assert second.lead == first.lead and not second.dm_sent and not second.replied
        assert len(ig) == 2 and len(sent(tg_outbox)) == 1 and Lead.objects.count() == 1

    def test_closed_or_old_lead_starts_a_new_one(self, configured, ig):
        first = services.handle_comment(comment(), ACCOUNT)
        Lead.objects.filter(pk=first.lead_id).update(status=LeadStatus.LOST)
        InstagramComment.objects.filter(pk=first.pk).update(created_at=timezone.now() - timedelta(days=8))
        second = services.handle_comment(comment(id="c-2"), ACCOUNT)
        assert second.lead_id != first.lead_id and second.dm_sent

    def test_api_errors_are_recorded(self, configured, ig):
        ig.fail["/messages"] = graph.InstagramError(400, "outside of allowed window")
        ig.fail["/replies"] = graph.InstagramError(0, "TimeoutError")
        stored = services.handle_comment(comment(), ACCOUNT)
        assert not stored.dm_sent and not stored.replied
        assert stored.error == "dm 400: outside of allowed window; reply 0: TimeoutError"
        assert Lead.objects.count() == 1  # the lead is kept even when Instagram refused

    def test_parallel_delivery_race(self, configured, ig, monkeypatch):
        def collide(**kwargs):
            raise IntegrityError("duplicate key")

        monkeypatch.setattr(InstagramComment.objects, "create", collide)
        assert services.handle_comment(comment(), ACCOUNT) is None
        assert ig == [] and not Lead.objects.exists()


class TestWebhook:
    def test_subscription_check(self, client, configured):
        params = {"hub.mode": "subscribe", "hub.verify_token": "verify-me", "hub.challenge": "12345"}
        response = client.get(URL, params)
        assert response.status_code == 200 and response.content == b"12345"
        assert client.get(URL, {**params, "hub.verify_token": "wrong"}).status_code == 403
        assert client.get(URL, {**params, "hub.mode": "unsubscribe"}).status_code == 403

    def test_off_until_configured(self, client, ig):
        assert client.get(URL, {"hub.mode": "subscribe"}).status_code == 404
        assert signed_post(client, {"object": "instagram"}).status_code == 404

    def test_signature_is_required(self, client, configured, ig):
        assert signed_post(client, {"object": "instagram"}, secret="forged").status_code == 403
        response = client.generic("POST", URL, b"{}", content_type="application/json")
        assert response.status_code == 403

    def test_bad_json(self, client, configured):
        body = b"not json"
        signature = "sha256=" + hmac.new(SECRET.encode(), body, hashlib.sha256).hexdigest()
        response = client.generic(
            "POST", URL, body, content_type="application/json", HTTP_X_HUB_SIGNATURE_256=signature
        )
        assert response.status_code == 400

    def test_comment_change_is_processed(self, client, configured, ig):
        payload = {
            "object": "instagram",
            "entry": [
                {"id": ACCOUNT, "time": 1, "changes": [{"field": "comments", "value": comment()}]},
                {"id": "someone-else", "changes": [{"field": "comments", "value": comment(id="c-9")}]},
                {"id": ACCOUNT, "changes": [{"field": "mentions", "value": comment(id="c-8")}]},
                {"id": ACCOUNT, "changes": [{"field": "comments", "value": "broken"}]},
            ],
        }
        assert signed_post(client, payload).status_code == 200
        assert list(InstagramComment.objects.values_list("comment_id", flat=True)) == ["c-1"]

    def test_other_objects_are_acknowledged(self, client, configured, ig):
        assert signed_post(client, {"object": "page", "entry": [{"id": ACCOUNT}]}).status_code == 200
        assert signed_post(client, {"object": "instagram"}).status_code == 200
        assert ig == []


class TestTokenTask:
    def test_not_configured(self, ig):
        assert tasks.refresh_token() is False and ig == []

    def test_success_and_failure(self, configured, ig):
        ig.replies["refresh_access_token"] = {"access_token": "fresh", "expires_in": 100}
        assert tasks.refresh_token() is True
        ig.fail["refresh_access_token"] = graph.InstagramError(400, "expired")
        assert tasks.refresh_token() is False


class TestWeeklyReport:
    def seed(self):
        Lead.objects.create(name="A", phone="+998901111111", business_type="trade", source="site")
        Lead.objects.create(name="B", phone="+998902222222", business_type="cafe", source="other")
        Lead.objects.create(name="C", phone="+998903333333", business_type="cafe", status=LeadStatus.WON)
        old = Lead.objects.create(name="D", instagram_username="d", business_type="other", source="instagram")
        Lead.objects.filter(pk=old.pk).update(created_at=timezone.now() - timedelta(days=10))
        InstagramComment.objects.create(
            comment_id="c1", from_id="1", username="x", text="BOT", keyword="BOT", dm_sent=True
        )
        InstagramComment.objects.create(comment_id="c2", from_id="2", username="y", text="BOT", keyword="BOT")

    def test_report_with_instagram_numbers(self, configured, ig, owner, tg_outbox):
        self.seed()
        InstagramSnapshot.objects.create(date=date(2000, 1, 1), followers=100, media_count=1)
        ig.replies["/me?"] = {"followers_count": 112, "media_count": 3}
        assert tasks.weekly_report() == 1
        (message,) = sent(tg_outbox)
        body = message["text"]
        assert "Haftalik hisobot" in body and "Yangi arizalar: <b>3</b>" in body
        assert "sayt 3 · Instagram 0 · Telegram 0" in body  # "other" counts as the site
        assert "Mijoz bo'ldi: <b>1</b>" in body and "Javob kutayotgan yangi arizalar: <b>3</b>" in body
        assert "obunachilari: <b>112</b> (+12)" in body and "Postlar: 3" in body
        assert "Kalit so'zli izohlar: 2 · Direct yuborildi: 1" in body
        snapshot = InstagramSnapshot.objects.order_by("-date").first()
        assert (snapshot.followers, snapshot.media_count) == (112, 3) and "112 followers" in str(snapshot)
        assert tasks.weekly_report() == 0  # once a day, even if beat fires twice

    def test_first_week_and_failed_stats(self, configured, ig):
        ig.replies["/me?"] = {"followers_count": 50}
        data = report.build()
        assert data.followers == 50 and data.followers_delta is None and data.media_count == 0
        assert "(o'zgarmadi)" in report.render(data, "uz")
        ig.fail["/me?"] = graph.InstagramError(0, "offline")
        data = report.build()
        assert data.followers is None and "obunachi" not in report.render(data, "uz")

    def test_without_instagram_and_in_other_languages(self, ig):
        data = report.build()
        assert ig == [] and data.followers is None
        ru = report.render(data, "ru")
        assert "Недельный отчёт" in ru and "Новые заявки: <b>0</b>" in ru
        assert "сайт" not in ru and "Комментарии" not in ru
        assert "Weekly report" in report.render(data, "en")
        assert "Haftalik hisobot" in report.render(data, "de")

    def test_nobody_to_tell(self, configured, ig, super_admin, tg_outbox):
        assert tasks.weekly_report() == 0  # owner has no Telegram linked
        assert sent(tg_outbox) == []

    def test_paused_bot(self, owner, tg_outbox):
        row = PlatformPricing.current()
        row.telegram_bot_enabled = False
        row.save()
        cache.clear()
        assert tasks.weekly_report() == 0 and sent(tg_outbox) == []
