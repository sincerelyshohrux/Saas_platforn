import pytest

from apps.accounts.models import User
from apps.accounts.tests.factories import UserFactory

pytestmark = pytest.mark.django_db


def test_login_and_refresh_record_last_seen(api_client):
    user = UserFactory(username="kuzatuv")
    user.set_password("Kuchli-Parol-2026!")
    user.must_change_password = False
    user.save()
    assert user.last_login is None
    response = api_client.post(
        "/api/v1/auth/login/", {"username": "kuzatuv", "password": "Kuchli-Parol-2026!"}, format="json"
    )
    assert response.status_code == 200
    first = User.objects.get(pk=user.pk).last_login
    assert first is not None
    User.objects.filter(pk=user.pk).update(last_login=None)
    refreshed = api_client.post("/api/v1/auth/refresh/", HTTP_X_REQUESTED_WITH="XMLHttpRequest")
    assert refreshed.status_code == 200, refreshed.json()
    assert User.objects.get(pk=user.pk).last_login is not None
