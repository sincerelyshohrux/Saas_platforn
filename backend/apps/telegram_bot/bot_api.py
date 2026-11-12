"""Minimal synchronous Telegram Bot API client (stdlib only).

The bot token is part of the request URL, so URLs and raw responses are never logged or put into
exception messages.
"""

import json
import logging
import urllib.error
import urllib.request

from django.conf import settings

logger = logging.getLogger(__name__)

API_ROOT = "https://api.telegram.org"


class TelegramError(Exception):
    def __init__(self, code: int, description: str, retry_after: int | None = None):
        super().__init__(f"telegram error {code}: {description}")
        self.code = code
        self.description = description
        self.retry_after = retry_after


def is_configured() -> bool:
    return bool(settings.TELEGRAM_BOT_TOKEN)


def _post(method: str, payload: dict, timeout: float) -> dict:
    url = f"{API_ROOT}/bot{settings.TELEGRAM_BOT_TOKEN}/{method}"
    body = json.dumps(payload).encode()
    request = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})  # noqa: S310 - fixed https Telegram host
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:  # noqa: S310 - fixed https host
            data = json.loads(response.read())
    except urllib.error.HTTPError as exc:
        try:
            data = json.loads(exc.read())
        except ValueError:
            raise TelegramError(exc.code, "http error") from None
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise TelegramError(0, type(exc).__name__) from None
    if not data.get("ok"):
        parameters = data.get("parameters") or {}
        raise TelegramError(
            int(data.get("error_code") or 0),
            str(data.get("description") or "error")[:200],
            parameters.get("retry_after"),
        )
    return data.get("result")


def call(method: str, payload: dict | None = None, *, timeout: float = 10) -> dict:
    if not is_configured():
        raise TelegramError(0, "bot not configured")
    return _post(method, payload or {}, timeout)
