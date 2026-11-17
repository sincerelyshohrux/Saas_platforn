"""Security hardening from docs/SECURITY_AUDIT.md: private files, API throttles, distributed login guessing,
XLSX zip bombs, WebSocket token expiry."""

import io
import zipfile
from datetime import timedelta
from pathlib import Path

import pytest
from asgiref.sync import async_to_sync
from channels.routing import URLRouter
from channels.testing import WebsocketCommunicator
from django.conf import settings
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework_simplejwt.tokens import AccessToken

from apps.accounts.tests.factories import DEFAULT_PASSWORD, UserFactory
from apps.billing.models import PaymentRequest
from apps.billing.tests.test_billing import create, pricing, submit  # noqa: F401 - pricing is a fixture
from apps.catalog.importers.readers import ImportFileError, check_xlsx_archive
from apps.core.authentication import TOKEN_VERSION_CLAIM
from apps.core.throttles import UserBurstThrottle
from apps.realtime.consumers import CLOSE_UNAUTHORIZED
from apps.realtime.routing import websocket_urlpatterns
from apps.shops.tests.factories import ShopFactory

LOGIN = "/api/v1/auth/login/"


# ---------------------------------------------------------------------------------------------- private files


@pytest.mark.django_db
class TestPrivateFiles:
    def test_receipt_is_stored_outside_public_media(self, auth_client, shop_admin, super_admin, pricing):  # noqa: F811
        client = auth_client(shop_admin)
        item = create(client).json()
        assert submit(client, item["id"]).status_code == 200
        stored = PaymentRequest.objects.get(pk=item["id"]).receipt
        assert (Path(settings.PRIVATE_MEDIA_ROOT) / stored).is_file()
        assert not (Path(settings.MEDIA_ROOT) / stored).exists()

        response = auth_client(super_admin).get(f"/api/v1/admin/payment-requests/{item['id']}/file/")
        assert response.status_code == 200
        assert response["Content-Disposition"].startswith("attachment")
        assert response["Content-Security-Policy"].startswith("sandbox")
        assert response["Cache-Control"] == "private, no-store"

    def test_private_storage_has_no_public_url(self):
        from apps.core.storage import private_storage

        with pytest.raises(NotImplementedError):
            private_storage.url("receipts/x.webp")

    def test_import_file_is_private(self, auth_client, shop_admin):
        content = b"kod;nom;narx\nA1;Sovun;1000\n"
        response = auth_client(shop_admin).post(
            "/api/v1/products/import/",
            {"file": SimpleUploadedFile("narx.csv", content, content_type="text/csv")},
            format="multipart",
        )
        assert response.status_code == 202
        from apps.catalog.models import ImportJob

        name = ImportJob.objects.get(pk=response.json()["job_id"]).file.name
        assert (Path(settings.PRIVATE_MEDIA_ROOT) / name).is_file()
        assert not (Path(settings.MEDIA_ROOT) / name).exists()


# ---------------------------------------------------------------------------------------------- throttles


@pytest.mark.django_db
def test_authenticated_requests_are_throttled(auth_client, shop_admin, monkeypatch):
    monkeypatch.setitem(UserBurstThrottle.THROTTLE_RATES, "user_burst", "3/min")
    client = auth_client(shop_admin)
    codes = [client.get("/api/v1/auth/me/").status_code for _ in range(4)]
    assert codes == [200, 200, 200, 429]


# ------------------------------------------------------------------------------------------ login guessing


def _login(client, username, password, ip):
    return client.post(LOGIN, {"username": username, "password": password}, format="json", REMOTE_ADDR=ip)


@pytest.mark.django_db
class TestDistributedGuessing:
    def _attack(self, client, username, count):
        for i in range(count):
            response = _login(client, username, "wrong-password-1A", f"203.0.113.{i % 250}")
            assert response.json()["code"] in ("invalid_credentials", "login_slowed")

    def test_many_ips_slow_down_unknown_ips(self, api_client, shop_admin):
        self._attack(api_client, shop_admin.username, settings.LOGIN_USERNAME_SLOWDOWN_THRESHOLD)
        response = _login(api_client, shop_admin.username, DEFAULT_PASSWORD, "198.51.100.7")
        assert response.status_code == 423 and response.json()["code"] == "login_slowed"

    def test_known_ip_is_not_slowed(self, api_client, shop_admin):
        assert _login(api_client, shop_admin.username, DEFAULT_PASSWORD, "192.0.2.10").status_code == 200
        self._attack(api_client, shop_admin.username, settings.LOGIN_USERNAME_SLOWDOWN_THRESHOLD)
        assert _login(api_client, shop_admin.username, DEFAULT_PASSWORD, "192.0.2.10").status_code == 200

    def test_slowdown_expires(self, api_client, shop_admin):
        from django.core.cache import cache

        from apps.accounts import lockout

        self._attack(api_client, shop_admin.username, settings.LOGIN_USERNAME_SLOWDOWN_THRESHOLD)
        _, slow_key, _ = lockout._user_keys(shop_admin.username, "198.51.100.7")
        cache.delete(slow_key)  # what the 30 s TTL does
        assert _login(api_client, shop_admin.username, DEFAULT_PASSWORD, "198.51.100.7").status_code == 200


# ---------------------------------------------------------------------------------------------- xlsx


def _zip(members: dict[str, bytes]) -> io.BytesIO:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, data in members.items():
            archive.writestr(name, data)
    buffer.seek(0)
    return buffer


def test_xlsx_zip_bomb_is_refused():
    bomb = _zip({"xl/sharedStrings.xml": b"\x00" * (20 * 1024 * 1024)})
    with pytest.raises(ImportFileError):
        check_xlsx_archive(bomb)
    assert bomb.tell() == 0  # rewound for the next reader


def test_normal_archive_passes():
    check_xlsx_archive(_zip({"xl/workbook.xml": b"<workbook>" + bytes(range(256)) * 40 + b"</workbook>"}))


# ---------------------------------------------------------------------------------------------- websocket


@pytest.mark.django_db(transaction=True)
def test_socket_closes_when_access_token_expires():
    admin = UserFactory(shop=ShopFactory())
    token = AccessToken.for_user(admin)
    token[TOKEN_VERSION_CLAIM] = admin.token_version
    token.set_exp(lifetime=timedelta(seconds=1))

    async def scenario():
        socket = WebsocketCommunicator(URLRouter(websocket_urlpatterns), "/ws/shop/")
        connected, _ = await socket.connect()
        assert connected
        await socket.send_json_to({"type": "auth", "token": str(token)})
        assert await socket.receive_json_from() == {"type": "ready"}
        output = await socket.receive_output(timeout=3)
        assert output == {"type": "websocket.close", "code": CLOSE_UNAUTHORIZED}

    async_to_sync(scenario)()
