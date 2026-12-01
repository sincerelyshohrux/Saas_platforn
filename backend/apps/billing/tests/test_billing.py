import html
import io
from datetime import timedelta
from decimal import Decimal as D

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.utils import timezone
from PIL import Image

from apps.billing.models import PaymentRequest, RequestStatus
from apps.shops.models import PlatformPricing, SubscriptionPayment

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def _media_root(settings, tmp_path):
    settings.MEDIA_ROOT = tmp_path / "media"


@pytest.fixture
def pricing():
    row = PlatformPricing.current()
    row.monthly_price = D("150000.00")
    row.discount_3m = D("5")
    row.pay_card_number = "8600 1234 5678 9012"
    row.pay_card_holder = "KARVON MCHJ"
    row.save()
    return row


def receipt_png() -> SimpleUploadedFile:
    buffer = io.BytesIO()
    Image.new("RGB", (600, 900), (240, 240, 240)).save(buffer, format="PNG")
    return SimpleUploadedFile("chek.png", buffer.getvalue(), content_type="image/png")


def create(client, period="3m"):
    return client.post("/api/v1/shop/billing/requests/", {"period": period}, format="json")


def submit(client, request_id, upload=None):
    return client.post(
        f"/api/v1/shop/billing/requests/{request_id}/receipt/",
        {"file": upload or receipt_png(), "note": "Click orqali"},
        format="multipart",
    )


class TestShopFlow:
    def test_disabled_until_owner_sets_payment_details(self, auth_client, shop_admin):
        client = auth_client(shop_admin)
        assert client.get("/api/v1/shop/billing/").json()["enabled"] is False
        assert create(client).json()["code"] == "payments_disabled"

    def test_invoice_snapshots_the_price(self, auth_client, shop_admin, pricing):
        client = auth_client(shop_admin)
        body = create(client).json()
        assert body["reference"].startswith("KRV-") and len(body["reference"]) == 10
        assert body["amount"] == "427500.00" and body["list_amount"] == "450000.00"
        pricing.monthly_price = D("999999.00")
        pricing.save()
        state = client.get("/api/v1/shop/billing/").json()
        assert state["open"]["amount"] == "427500.00"
        assert state["details"]["pay_card_holder"] == "KARVON MCHJ"

    def test_new_invoice_replaces_unpaid_one_but_not_one_under_review(self, auth_client, shop_admin, pricing):
        client = auth_client(shop_admin)
        first = create(client).json()
        second = create(client, "1m").json()
        assert PaymentRequest.objects.get(pk=first["id"]).status == RequestStatus.CANCELLED
        assert submit(client, second["id"]).status_code == 200
        response = create(client)
        assert response.status_code == 409 and response.json()["code"] == "payment_under_review"

    def test_works_with_expired_subscription(self, auth_client, shop, shop_admin, pricing):
        shop.plan_expires_at = timezone.now() - timedelta(days=3)
        shop.save()
        client = auth_client(shop_admin)
        created = create(client)
        assert created.status_code == 201
        assert submit(client, created.json()["id"]).status_code == 200

    def test_receipt_is_reencoded_and_not_public(self, auth_client, shop_admin, pricing, settings):
        client = auth_client(shop_admin)
        item = create(client).json()
        body = submit(client, item["id"]).json()
        assert body["status"] == "submitted" and body["has_receipt"] and body["receipt_type"] == "image/webp"
        stored = PaymentRequest.objects.get(pk=item["id"]).receipt
        assert stored.startswith("receipts/") and stored.endswith(".webp")
        assert "receipt" not in body  # the storage path never leaves the server

    def test_pdf_receipt_and_garbage_refused(self, auth_client, shop_admin, pricing):
        client = auth_client(shop_admin)
        item = create(client).json()
        bad = SimpleUploadedFile("x.png", b"not an image", content_type="image/png")
        assert submit(client, item["id"], bad).status_code == 400
        pdf = SimpleUploadedFile("chek.pdf", b"%PDF-1.4\n%test\n", content_type="application/pdf")
        assert submit(client, item["id"], pdf).json()["receipt_type"] == "application/pdf"

    def test_cancel_only_pending(self, auth_client, shop_admin, pricing):
        client = auth_client(shop_admin)
        item = create(client).json()
        assert (
            client.post(f"/api/v1/shop/billing/requests/{item['id']}/cancel/").json()["status"] == "cancelled"
        )
        assert client.post(f"/api/v1/shop/billing/requests/{item['id']}/cancel/").status_code == 409

    def test_other_shop_and_staff_cannot_touch_it(
        self, auth_client, shop_admin, other_shop_admin, agent, pricing
    ):
        item = create(auth_client(shop_admin)).json()
        assert submit(auth_client(other_shop_admin), item["id"]).status_code == 404
        assert auth_client(agent).get("/api/v1/shop/billing/").status_code == 403

    def test_unlimited_shop_does_not_pay(self, auth_client, shop, shop_admin, pricing):
        shop.plan_expires_at = None
        shop.save()
        assert create(auth_client(shop_admin)).json()["code"] == "subscription_unlimited"


class TestOwnerReview:
    def test_owner_is_told_on_telegram_when_a_receipt_arrives(
        self, auth_client, shop, shop_admin, super_admin, pricing, tg_outbox,
        django_capture_on_commit_callbacks,
    ):  # fmt: skip
        super_admin.telegram_chat_id = 7070
        super_admin.save()
        client = auth_client(shop_admin)
        with django_capture_on_commit_callbacks(execute=True):
            create(client, period="3m")  # a fresh invoice alone tells nobody
        assert [c for c in tg_outbox if c[0] == "sendMessage"] == []
        item = PaymentRequest.objects.get(status=RequestStatus.PENDING)
        with django_capture_on_commit_callbacks(execute=True):
            submit(client, item.id)
        messages = [c[1] for c in tg_outbox if c[0] == "sendMessage"]
        assert len(messages) == 1 and messages[0]["chat_id"] == 7070
        body = messages[0]["text"]
        assert html.escape(shop.name) in body and "3 oylik" in body
        assert "427 500" in body and item.reference in body

    def test_owner_without_telegram_gets_nothing(
        self, auth_client, shop_admin, super_admin, pricing, tg_outbox, django_capture_on_commit_callbacks
    ):
        client = auth_client(shop_admin)
        item = create(client).json()
        with django_capture_on_commit_callbacks(execute=True):
            submit(client, item["id"])
        assert [c for c in tg_outbox if c[0] == "sendMessage"] == []

    def test_approve_extends_once(self, auth_client, shop, shop_admin, super_admin, pricing, tg_outbox,
                                  django_capture_on_commit_callbacks):  # fmt: skip
        shop_admin.telegram_chat_id = 4242
        shop_admin.save()
        before = shop.plan_expires_at
        client = auth_client(shop_admin)
        item = create(client).json()
        submit(client, item["id"])
        owner = auth_client(super_admin)
        queue = owner.get("/api/v1/admin/payment-requests/").json()
        assert queue["count"] == 1 and queue["results"][0]["shop"]["name"] == shop.name
        file = owner.get(f"/api/v1/admin/payment-requests/{item['id']}/file/")
        assert file.status_code == 200 and file["Content-Type"] == "image/webp"
        assert file["Cache-Control"] == "private, no-store"

        with django_capture_on_commit_callbacks(execute=True):
            approved = owner.post(f"/api/v1/admin/payment-requests/{item['id']}/approve/")
        assert approved.status_code == 200 and approved.json()["status"] == "approved"
        shop.refresh_from_db()
        assert shop.plan_expires_at >= before + timedelta(days=89)
        payment = SubscriptionPayment.objects.get(request__id=item["id"])
        assert payment.amount == D("427500.00") and payment.note == item["reference"]
        assert owner.post(f"/api/v1/admin/payment-requests/{item['id']}/approve/").status_code == 409
        assert any("✅" in call[1]["text"] for call in tg_outbox if call[0] == "sendMessage")

    def test_reject_needs_reason_and_allows_new_invoice(self, auth_client, shop_admin, super_admin, pricing):
        client = auth_client(shop_admin)
        item = create(client).json()
        submit(client, item["id"])
        owner = auth_client(super_admin)
        url = f"/api/v1/admin/payment-requests/{item['id']}/reject/"
        assert owner.post(url, {"reason": ""}, format="json").status_code == 400
        assert (
            owner.post(url, {"reason": "Summa kelmadi"}, format="json").json()["reject_reason"]
            == "Summa kelmadi"
        )
        assert create(client).status_code == 201

    def test_shop_admin_cannot_review(self, auth_client, shop_admin, pricing):
        client = auth_client(shop_admin)
        item = create(client).json()
        assert client.post(f"/api/v1/admin/payment-requests/{item['id']}/approve/").status_code == 403
        assert client.get(f"/api/v1/admin/payment-requests/{item['id']}/file/").status_code == 403

    def test_card_number_is_normalized(self, auth_client, super_admin):
        owner = auth_client(super_admin)
        response = owner.patch(
            "/api/v1/admin/pricing/", {"pay_card_number": "8600-1234 56789012"}, format="json"
        )
        assert response.json()["pay_card_number"] == "8600 1234 5678 9012"
        assert (
            owner.patch("/api/v1/admin/pricing/", {"pay_card_number": "1234"}, format="json").status_code
            == 400
        )
