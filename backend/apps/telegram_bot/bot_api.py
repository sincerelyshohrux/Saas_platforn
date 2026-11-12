"""Minimal synchronous Telegram Bot API client (stdlib only).

The bot token is part of the request URL, so URLs and raw responses are never logged or put into
exception messages.
"""

import json
import logging
import secrets
import ssl
import urllib.error
import urllib.request
from functools import cache

import certifi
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


@cache
def _tls_context() -> ssl.SSLContext:
    """Verify Telegram against certifi's CA bundle: python.org builds on macOS (and slim images) may ship
    without system CA certificates, which made every call fail with CERTIFICATE_VERIFY_FAILED."""
    return ssl.create_default_context(cafile=certifi.where())


def _multipart(payload: dict, files: dict[str, tuple[str, bytes, str]]) -> tuple[bytes, str]:
    boundary = f"karvon{secrets.token_hex(12)}"
    parts: list[bytes] = []
    for name, value in payload.items():
        parts.append(
            f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{value}\r\n'.encode()
        )
    for name, (filename, content, content_type) in files.items():
        head = (
            f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"; filename="{filename}"\r\n'
            f"Content-Type: {content_type}\r\n\r\n"
        )
        parts.append(head.encode() + content + b"\r\n")
    parts.append(f"--{boundary}--\r\n".encode())
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


def _post(method: str, payload: dict, timeout: float, files: dict | None = None) -> dict:
    url = f"{API_ROOT}/bot{settings.TELEGRAM_BOT_TOKEN}/{method}"
    if files:
        body, content_type = _multipart(payload, files)
    else:
        body, content_type = json.dumps(payload).encode(), "application/json"
    request = urllib.request.Request(url, data=body, headers={"Content-Type": content_type})  # noqa: S310 - fixed https Telegram host
    try:
        with urllib.request.urlopen(request, timeout=timeout, context=_tls_context()) as response:  # noqa: S310 - fixed https host
            data = json.loads(response.read())
    except urllib.error.HTTPError as exc:
        try:
            data = json.loads(exc.read())
        except ValueError:
            raise TelegramError(exc.code, "http error") from None
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        # The reason never contains the URL (and so never the token); it says *why*, e.g. an SSL failure.
        reason = getattr(exc, "reason", exc)
        raise TelegramError(0, f"{type(exc).__name__}: {str(reason)[:150]}") from None
    if not data.get("ok"):
        parameters = data.get("parameters") or {}
        raise TelegramError(
            int(data.get("error_code") or 0),
            str(data.get("description") or "error")[:200],
            parameters.get("retry_after"),
        )
    return data.get("result")


def call(method: str, payload: dict | None = None, *, timeout: float = 10, files: dict | None = None) -> dict:
    """`files` = {field: (filename, bytes, content type)} sends multipart (e.g. sendDocument)."""
    if not is_configured():
        raise TelegramError(0, "bot not configured")
    if files:
        return _post(method, payload or {}, timeout, files)
    return _post(method, payload or {}, timeout)
