import pytest

from apps.core.request import get_client_ip
from config.settings.checks import InsecureSettingError, validate_production_secrets


@pytest.mark.django_db
def test_health(api_client):
    response = api_client.get("/api/v1/health/")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "db": True, "cache": True}


GOOD_SECRET = "Zq8v-3kLp_9wXr2TmB7nYc4HsJ6dFg1Ae5UiKo0QlVbNzMxWyPtRuGhEjCfDsAa"
GOOD_JWT = "Hn4Lq9Wz-Xc2Vb7Nm1Kj6Pt3Ry8Ue5Io0Sa"


class TestProductionSecrets:
    def test_accepts_strong_values(self):
        validate_production_secrets(GOOD_SECRET, GOOD_JWT)

    @pytest.mark.parametrize(
        ("secret", "jwt"),
        [
            ("short", GOOD_JWT),
            (GOOD_SECRET, "short"),
            ("dev-insecure-" + GOOD_SECRET, GOOD_JWT),
            ("a" * 60, GOOD_JWT),
            (GOOD_SECRET, GOOD_SECRET),
        ],
    )
    def test_rejects_weak_values(self, secret, jwt):
        with pytest.raises(InsecureSettingError):
            validate_production_secrets(secret, jwt)


class FakeRequest:
    def __init__(self, meta):
        self.META = meta


class TestClientIp:
    def test_ignores_forwarded_for_without_proxies(self, settings):
        settings.REST_FRAMEWORK = {**settings.REST_FRAMEWORK, "NUM_PROXIES": 0}
        request = FakeRequest({"REMOTE_ADDR": "10.0.0.1", "HTTP_X_FORWARDED_FOR": "1.2.3.4"})
        assert get_client_ip(request) == "10.0.0.1"

    def test_uses_last_trusted_hop(self, settings):
        settings.REST_FRAMEWORK = {**settings.REST_FRAMEWORK, "NUM_PROXIES": 1}
        request = FakeRequest({"REMOTE_ADDR": "10.0.0.1", "HTTP_X_FORWARDED_FOR": "6.6.6.6, 1.2.3.4"})
        assert get_client_ip(request) == "1.2.3.4"
