"""Minimal Instagram Graph API client (Instagram API with Instagram Login, host graph.instagram.com).

The access token travels only in the Authorization header (or the refresh query); URLs, tokens and raw
responses are never logged or put into exception messages.
"""

import json
import ssl
import urllib.error
import urllib.parse
import urllib.request
from datetime import timedelta
from functools import cache

import certifi
from django.conf import settings
from django.utils import timezone

API_ROOT = "https://graph.instagram.com"


class InstagramError(Exception):
    def __init__(self, code: int, message: str):
        super().__init__(f"instagram error {code}: {message}")
        self.code = code
        self.message = message


def is_configured() -> bool:
    return bool(settings.INSTAGRAM_ACCOUNT_ID and settings.INSTAGRAM_APP_SECRET and access_token())


def access_token() -> str:
    from .models import InstagramToken

    stored = InstagramToken.objects.filter(pk=1).values_list("access_token", flat=True).first()
    return stored or settings.INSTAGRAM_ACCESS_TOKEN


@cache
def _tls_context() -> ssl.SSLContext:
    return ssl.create_default_context(cafile=certifi.where())


def _request(method: str, url: str, headers: dict, body: bytes | None, timeout: float) -> dict:
    request = urllib.request.Request(url, data=body, method=method, headers=headers)  # noqa: S310 - fixed https host
    try:
        with urllib.request.urlopen(request, timeout=timeout, context=_tls_context()) as response:  # noqa: S310
            return json.loads(response.read() or b"{}")
    except urllib.error.HTTPError as exc:
        try:
            data = json.loads(exc.read())
        except ValueError:
            raise InstagramError(exc.code, "http error") from None
        error = data.get("error") or {}
        raise InstagramError(exc.code, str(error.get("message", "error"))[:200]) from None
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        reason = getattr(exc, "reason", exc)
        raise InstagramError(0, f"{type(exc).__name__}: {str(reason)[:150]}") from None


def _call(method: str, path: str, payload: dict | None = None, query: dict | None = None) -> dict:
    url = f"{API_ROOT}/{settings.INSTAGRAM_API_VERSION}/{path}"
    if query:
        url = f"{url}?{urllib.parse.urlencode(query)}"
    headers = {"Authorization": f"Bearer {access_token()}"}
    body = None
    if payload is not None:
        headers["Content-Type"] = "application/json"
        body = json.dumps(payload).encode()
    return _request(method, url, headers, body, timeout=10)


def private_reply(comment_id: str, text: str) -> dict:
    """One Direct message to the commenter (allowed once per comment, within 7 days of it)."""
    return _call(
        "POST",
        f"{settings.INSTAGRAM_ACCOUNT_ID}/messages",
        {"recipient": {"comment_id": comment_id}, "message": {"text": text}},
    )


def reply_to_comment(comment_id: str, text: str) -> dict:
    return _call("POST", f"{comment_id}/replies", {"message": text})


def account_stats() -> dict:
    return _call("GET", "me", query={"fields": "user_id,username,followers_count,media_count"})


def refresh_token() -> None:
    """Swap the long-lived token for a fresh 60-day one and keep it in the database."""
    from .models import InstagramToken

    query = urllib.parse.urlencode({"grant_type": "ig_refresh_token", "access_token": access_token()})
    data = _request("GET", f"{API_ROOT}/refresh_access_token?{query}", {}, None, timeout=10)
    token = data.get("access_token")
    if not token:
        raise InstagramError(0, "no token in refresh response")
    now = timezone.now()
    seconds = int(data.get("expires_in") or 0)
    expires = now + timedelta(seconds=seconds) if seconds else None
    InstagramToken.objects.update_or_create(
        pk=1, defaults={"access_token": token, "expires_at": expires, "refreshed_at": now}
    )


# ---------------------------------------------------------------- Content Publishing (Reels)


def create_container(payload: dict) -> dict:
    """Step 1: Meta downloads the video from payload["video_url"] and starts processing it."""
    return _call("POST", f"{settings.INSTAGRAM_ACCOUNT_ID}/media", payload)


def container_status(container_id: str) -> dict:
    """IN_PROGRESS → FINISHED (or ERROR / EXPIRED)."""
    return _call("GET", container_id, query={"fields": "status_code"})


def publish_container(container_id: str) -> dict:
    """Step 2: the processed container goes live; returns the new media id."""
    return _call("POST", f"{settings.INSTAGRAM_ACCOUNT_ID}/media_publish", {"creation_id": container_id})


def media_permalink(media_id: str) -> dict:
    return _call("GET", media_id, query={"fields": "permalink"})
