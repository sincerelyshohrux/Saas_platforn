"""config/sentry.py with a stand-in SDK (the real one is only installed in the production image)."""

import sys
import types

from config import sentry


def fake_sdk(monkeypatch) -> dict:
    calls: dict = {"ignored": []}

    def module(name: str, **attrs) -> types.ModuleType:
        mod = types.ModuleType(name)
        mod.__dict__.update(attrs)
        monkeypatch.setitem(sys.modules, name, mod)
        return mod

    module("sentry_sdk", init=lambda **kwargs: calls.update(init=kwargs))
    module("sentry_sdk.integrations")
    module("sentry_sdk.integrations.django", DjangoIntegration=lambda: "django")
    module("sentry_sdk.integrations.celery", CeleryIntegration=lambda **kwargs: ("celery", kwargs))
    module("sentry_sdk.integrations.logging", ignore_logger=calls["ignored"].append)
    return calls


def test_off_without_dsn(monkeypatch):
    calls = fake_sdk(monkeypatch)
    assert sentry.init("", environment="production") is False
    assert "init" not in calls


def test_errors_only_and_no_personal_data(monkeypatch):
    calls = fake_sdk(monkeypatch)
    assert sentry.init("https://key@o1.ingest.sentry.io/1", environment="production", release="abc") is True
    options = calls["init"]
    assert options["send_default_pii"] is False
    assert options["traces_sample_rate"] == 0.0
    assert options["environment"] == "production" and options["release"] == "abc"
    assert options["integrations"] == ["django", ("celery", {"monitor_beat_tasks": False})]
    assert calls["ignored"] == ["django.security.DisallowedHost"]
