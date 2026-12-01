"""Error reporting to Sentry (production only, off until SENTRY_DSN is set).

Errors only by default: performance tracing costs quota, so SENTRY_TRACES_SAMPLE_RATE stays 0 unless set.
No personal data: `send_default_pii=False` keeps user IPs, cookies and auth headers out, and the default
scrubber removes fields such as password, token and secret from request bodies.
"""

from __future__ import annotations

# Noise, not bugs: internet scanners hitting the server by IP or a foreign Host header.
IGNORED_LOGGERS = ("django.security.DisallowedHost",)


def init(dsn: str, *, environment: str, release: str = "", traces_sample_rate: float = 0.0) -> bool:
    """Start the SDK when a DSN is given. Returns True when reporting is on."""
    if not dsn:
        return False
    import sentry_sdk
    from sentry_sdk.integrations.celery import CeleryIntegration
    from sentry_sdk.integrations.django import DjangoIntegration
    from sentry_sdk.integrations.logging import ignore_logger

    sentry_sdk.init(
        dsn=dsn,
        environment=environment,
        release=release or None,
        integrations=[DjangoIntegration(), CeleryIntegration(monitor_beat_tasks=False)],
        send_default_pii=False,
        traces_sample_rate=traces_sample_rate,
        max_request_body_size="small",
    )
    for name in IGNORED_LOGGERS:
        ignore_logger(name)
    return True
