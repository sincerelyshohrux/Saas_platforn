"""Telegram Mini App `initData` validation (https://core.telegram.org/bots/webapps).

secret = HMAC_SHA256(key="WebAppData", msg=bot_token)
hash   = hex(HMAC_SHA256(key=secret, msg=data_check_string)), where data_check_string is every received
         field except `hash`, as `key=value`, sorted by key, joined with "\\n".
The raw initData is never logged.
"""

import hashlib
import hmac
import json
import time
from urllib.parse import parse_qsl

from django.conf import settings


class InvalidInitData(Exception):
    """initData is missing, forged, malformed or too old."""


def _secret(bot_token: str) -> bytes:
    return hmac.new(b"WebAppData", bot_token.encode(), hashlib.sha256).digest()


def sign(fields: dict[str, str], bot_token: str) -> str:
    """Build a signed initData query string (used by tests and local QA tooling)."""
    from urllib.parse import urlencode

    check = "\n".join(f"{key}={fields[key]}" for key in sorted(fields))
    digest = hmac.new(_secret(bot_token), check.encode(), hashlib.sha256).hexdigest()
    return urlencode({**fields, "hash": digest})


def validate(init_data: str, *, bot_token: str | None = None, max_age: int | None = None, now=None) -> dict:
    """Return the Telegram `user` object of a valid initData, or raise InvalidInitData."""
    token = bot_token if bot_token is not None else settings.TELEGRAM_BOT_TOKEN
    if not token or not init_data or len(init_data) > 4096:
        raise InvalidInitData
    try:
        pairs = parse_qsl(init_data, keep_blank_values=True, strict_parsing=True)
    except ValueError as exc:
        raise InvalidInitData from exc
    fields = dict(pairs)
    if len(fields) != len(pairs):  # duplicated keys: refuse instead of guessing
        raise InvalidInitData
    received = fields.pop("hash", "")
    check = "\n".join(f"{key}={fields[key]}" for key in sorted(fields))
    expected = hmac.new(_secret(token), check.encode(), hashlib.sha256).hexdigest()
    if not received or not hmac.compare_digest(expected, received):
        raise InvalidInitData
    try:
        auth_date = int(fields.get("auth_date", ""))
    except ValueError as exc:
        raise InvalidInitData from exc
    limit = max_age if max_age is not None else settings.TELEGRAM_INITDATA_MAX_AGE
    current = time.time() if now is None else now
    if auth_date > current + 60 or current - auth_date > limit:
        raise InvalidInitData
    try:
        user = json.loads(fields.get("user", ""))
    except ValueError as exc:
        raise InvalidInitData from exc
    if not isinstance(user, dict) or not isinstance(user.get("id"), int) or user.get("is_bot"):
        raise InvalidInitData
    return user
