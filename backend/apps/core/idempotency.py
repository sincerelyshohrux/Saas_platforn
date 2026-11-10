"""Idempotency-Key support for money/stock-changing POST endpoints.

Flow:
1. Insert (user, key, request_hash, status NULL) in its own committed transaction.
   A concurrent duplicate blocks on the unique index until the first insert commits, then fails.
2. Run the view. On 2xx store the response; on any other status delete the record so a retry re-executes.
3. Duplicate key: same hash + stored response → replay; still NULL → 409; different hash → 422.
"""

import functools
import hashlib
import json
import uuid
from datetime import timedelta

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework import status
from rest_framework.renderers import JSONRenderer
from rest_framework.response import Response

from .errors import BusinessError
from .models import IdempotencyRecord

HEADER = "Idempotency-Key"


def _request_hash(request) -> str:
    try:
        body = json.dumps(request.data, sort_keys=True, default=str, ensure_ascii=False)
    except (TypeError, ValueError):
        body = repr(request.data)
    raw = f"{request.method}\n{request.path}\n{body}"
    return hashlib.sha256(raw.encode()).hexdigest()


def _parse_key(request) -> uuid.UUID:
    raw = request.headers.get(HEADER)
    if not raw:
        raise BusinessError(
            "idempotency_key_required",
            "Idempotency-Key sarlavhasi talab qilinadi.",
            fields={HEADER: ["Majburiy maydon."]},
        )
    try:
        return uuid.UUID(raw.strip())
    except ValueError as exc:
        raise BusinessError(
            "idempotency_key_required",
            "Idempotency-Key UUID formatida bo'lishi kerak.",
            fields={HEADER: ["UUID formatida bo'lishi kerak."]},
        ) from exc


def _existing(user, key, request_hash):
    record = IdempotencyRecord.objects.filter(user=user, key=key).first()
    if record is None:
        return None
    if record.request_hash != request_hash:
        raise BusinessError(
            "idempotency_mismatch",
            "Bu Idempotency-Key boshqa so'rov uchun ishlatilgan.",
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
        )
    if record.status_code is None:
        stale_before = timezone.now() - timedelta(seconds=settings.IDEMPOTENCY_STALE_SECONDS)
        if record.created_at < stale_before:
            # The original request died without cleanup; allow a fresh attempt.
            record.delete()
            return None
        raise BusinessError(
            "idempotency_in_progress",
            "Bu so'rov hali bajarilmoqda.",
            status_code=status.HTTP_409_CONFLICT,
        )
    response = Response(record.response_body, status=record.status_code)
    response["Idempotent-Replayed"] = "true"
    return response


def idempotent(view_method):
    """Decorator for APIView/ViewSet methods: `@idempotent def create(self, request, ...)`."""

    @functools.wraps(view_method)
    def wrapper(self, request, *args, **kwargs):
        user = request.user
        key = _parse_key(request)
        request_hash = _request_hash(request)

        replay = _existing(user, key, request_hash)
        if replay is not None:
            return replay

        try:
            with transaction.atomic():
                record = IdempotencyRecord.objects.create(
                    user=user, shop_id=getattr(user, "shop_id", None), key=key, request_hash=request_hash
                )
        except IntegrityError:
            replay = _existing(user, key, request_hash)
            if replay is not None:
                return replay
            raise BusinessError(
                "idempotency_in_progress",
                "Bu so'rov hali bajarilmoqda.",
                status_code=status.HTTP_409_CONFLICT,
            ) from None

        try:
            response = view_method(self, request, *args, **kwargs)
        except BaseException:
            IdempotencyRecord.objects.filter(pk=record.pk).delete()
            raise

        if 200 <= response.status_code < 300:
            body = json.loads(JSONRenderer().render(response.data)) if response.data is not None else None
            IdempotencyRecord.objects.filter(pk=record.pk).update(
                status_code=response.status_code, response_body=body
            )
        else:
            IdempotencyRecord.objects.filter(pk=record.pk).delete()
        return response

    return wrapper


def purge_expired(now=None) -> int:
    now = now or timezone.now()
    cutoff = now - timedelta(hours=settings.IDEMPOTENCY_TTL_HOURS)
    deleted, _ = IdempotencyRecord.objects.filter(created_at__lt=cutoff).delete()
    return deleted
