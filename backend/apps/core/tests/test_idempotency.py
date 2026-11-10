import threading
import uuid
from datetime import timedelta

import pytest
from django.db import connection
from django.utils import timezone

from apps.accounts.tokens import issue_tokens
from apps.core.idempotency import purge_expired
from apps.core.models import IdempotencyRecord
from apps.core.tests import urls as test_urls

pytestmark = [pytest.mark.urls("apps.core.tests.urls")]

URL = "/t/idempotent/"


@pytest.fixture(autouse=True)
def reset_counter():
    test_urls.CALLS["count"] = 0


def post(client, key, data=None):
    headers = {} if key is None else {"HTTP_IDEMPOTENCY_KEY": str(key)}
    return client.post(URL, data or {"a": 1}, format="json", **headers)


@pytest.mark.django_db
class TestIdempotency:
    def test_key_required(self, auth_client, shop_admin):
        response = post(auth_client(shop_admin), None)
        assert response.status_code == 400
        assert response.json()["code"] == "idempotency_key_required"

    def test_key_must_be_uuid(self, auth_client, shop_admin):
        response = post(auth_client(shop_admin), "abc")
        assert response.status_code == 400
        assert response.json()["code"] == "idempotency_key_required"

    def test_replay_returns_stored_response_without_reexecuting(self, auth_client, shop_admin):
        client, key = auth_client(shop_admin), uuid.uuid4()
        first = post(client, key)
        second = post(client, key)
        assert first.status_code == second.status_code == 201
        assert first.json() == second.json() == {"call": 1, "total": "12500.00"}
        assert second["Idempotent-Replayed"] == "true"
        assert test_urls.CALLS["count"] == 1

    def test_same_key_different_body_is_422(self, auth_client, shop_admin):
        client, key = auth_client(shop_admin), uuid.uuid4()
        post(client, key, {"a": 1})
        response = post(client, key, {"a": 2})
        assert response.status_code == 422
        assert response.json()["code"] == "idempotency_mismatch"

    def test_in_progress_is_409(self, auth_client, shop_admin):
        client, key = auth_client(shop_admin), uuid.uuid4()
        client.post(URL, {"a": 1}, format="json", HTTP_IDEMPOTENCY_KEY=str(key))
        IdempotencyRecord.objects.filter(key=key).update(status_code=None, response_body=None)
        response = post(client, key)
        assert response.status_code == 409
        assert response.json()["code"] == "idempotency_in_progress"

    def test_stale_in_progress_record_is_retried(self, auth_client, shop_admin):
        client, key = auth_client(shop_admin), uuid.uuid4()
        post(client, key)
        IdempotencyRecord.objects.filter(key=key).update(
            status_code=None, created_at=timezone.now() - timedelta(minutes=10)
        )
        assert post(client, key).status_code == 201
        assert test_urls.CALLS["count"] == 2

    def test_failed_request_is_not_stored(self, auth_client, shop_admin):
        client, key = auth_client(shop_admin), uuid.uuid4()
        assert post(client, key, {"fail": True}).status_code == 400
        assert not IdempotencyRecord.objects.filter(key=key).exists()
        assert post(client, key, {"fail": True}).status_code == 400
        assert test_urls.CALLS["count"] == 2

    def test_keys_are_scoped_per_user(self, auth_client, shop_admin, other_shop_admin):
        key = uuid.uuid4()
        assert post(auth_client(shop_admin), key).json()["call"] == 1
        assert post(auth_client(other_shop_admin), key).json()["call"] == 2

    def test_purge_expired(self, auth_client, shop_admin):
        client = auth_client(shop_admin)
        old_key, new_key = uuid.uuid4(), uuid.uuid4()
        post(client, old_key)
        post(client, new_key)
        IdempotencyRecord.objects.filter(key=old_key).update(created_at=timezone.now() - timedelta(hours=25))
        assert purge_expired() == 1
        assert list(IdempotencyRecord.objects.values_list("key", flat=True)) == [new_key]


@pytest.mark.django_db(transaction=True)
def test_concurrent_duplicates_execute_once(shop_admin):
    """Real parallel requests on PostgreSQL: only one executes, the other gets 409 or a replay."""
    from rest_framework.test import APIClient

    access, _ = issue_tokens(shop_admin)
    key = str(uuid.uuid4())
    results: list[int] = []
    barrier = threading.Barrier(2)

    def worker():
        client = APIClient()
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")
        barrier.wait()
        try:
            response = client.post(URL, {"sleep": "0.3"}, format="json", HTTP_IDEMPOTENCY_KEY=key)
            results.append(response.status_code)
        finally:
            connection.close()

    threads = [threading.Thread(target=worker) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert test_urls.CALLS["count"] == 1
    assert sorted(results) in ([201, 409], [201, 201])
