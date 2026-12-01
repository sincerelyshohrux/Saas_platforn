"""Mobile app sessions (docs/MOBILE_PLAN.md, section 5).

Differences from the web session:
- tokens travel in JSON (no cookies in a native app); the refresh token lives in the OS keystore;
- every token is bound to a MobileDevice and dies when that device's generation changes;
- presenting an already-rotated refresh token is treated as theft: the device is revoked;
- a device that has not refreshed for MOBILE_IDLE_TIMEOUT must sign in again.
"""

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from rest_framework import status
from rest_framework_simplejwt.exceptions import TokenBackendError, TokenError
from rest_framework_simplejwt.state import token_backend
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken

from apps.audit.services import record
from apps.core.authentication import DEVICE_CLAIM, DEVICE_GENERATION_CLAIM, TOKEN_VERSION_CLAIM
from apps.core.errors import BusinessError
from apps.core.roles import Role

from .models import MobileDevice, User
from .services import authenticate_credentials, mark_seen
from .tokens import MobileRefreshToken, issue_mobile_tokens

# Customers use the Telegram Mini App and the platform owner uses the web dashboard.
MOBILE_ROLES = frozenset({Role.SHOP_ADMIN, Role.AGENT, Role.DRIVER})


class InvalidMobileSession(BusinessError):
    def __init__(self):
        super().__init__(
            "token_not_valid",
            "Sessiya muddati tugagan. Qaytadan kiring.",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )


def login(
    request, *, username: str, password: str, device_id, device_name: str, platform: str, app_version: str
) -> tuple[User, MobileDevice, str, str]:
    user = authenticate_credentials(request, username, password)
    if user.role not in MOBILE_ROLES:
        raise BusinessError(
            "mobile_role_not_allowed",
            (
                "Bu ilova do'kon xodimlari (admin, agent, haydovchi) uchun. "
                "Mijozlar Telegram bot orqali, platforma admini esa web orqali ishlaydi."
            ),
            status_code=status.HTTP_403_FORBIDDEN,
        )
    now = timezone.now()
    with transaction.atomic():
        device, created = MobileDevice.objects.select_for_update().get_or_create(
            user=user,
            device_id=device_id,
            defaults={
                "name": device_name,
                "platform": platform,
                "app_version": app_version,
                "last_seen_at": now,
            },
        )
        if not created:
            # A fresh password login on a known install starts a new token family.
            device.generation += 1
            device.name, device.platform, device.app_version = device_name, platform, app_version
            device.last_seen_at, device.revoked_at, device.revoke_reason = now, None, ""
            device.save()
        access, refresh = issue_mobile_tokens(user, device)
    record(
        "auth.mobile_login",
        user=user,
        shop=user.shop_id,
        obj=device,
        new={"device": device_name, "platform": platform},
        request=request,
    )
    return user, device, access, refresh


def _decode(raw: str) -> dict:
    """Verify signature and expiry only (the blacklist is checked separately to detect reuse)."""
    try:
        payload = token_backend.decode(raw, verify=True)
    except TokenBackendError as exc:
        raise InvalidMobileSession() from exc
    if payload.get("token_type") != "refresh" or DEVICE_CLAIM not in payload:
        raise InvalidMobileSession()
    return payload


def refresh(request, raw: str) -> tuple[str, str]:
    """Rotate a mobile refresh token. Reuse of a rotated token revokes the device (committed)."""
    payload = _decode(raw)
    reused = False
    with transaction.atomic():
        device = (
            MobileDevice.objects.select_for_update(of=("self",))
            .select_related("user", "user__shop")
            .filter(pk=payload[DEVICE_CLAIM], user_id=payload.get("user_id"))
            .first()
        )
        if device is None or not device.is_active:
            raise InvalidMobileSession()
        user = device.user

        if BlacklistedToken.objects.filter(token__jti=payload.get("jti")).exists():
            # An already-rotated token came back: the app replayed it or it was stolen. Ending the
            # whole device session is the only safe answer. Raised after the block so it commits.
            _revoke(device, "reuse")
            reused = True
        else:
            if (
                payload.get(DEVICE_GENERATION_CLAIM) != device.generation
                or payload.get(TOKEN_VERSION_CLAIM) != user.token_version
                or not user.is_active
                or user.role not in MOBILE_ROLES
                or timezone.now() - device.last_seen_at > settings.MOBILE_IDLE_TIMEOUT
            ):
                raise InvalidMobileSession()
            try:
                MobileRefreshToken(raw).blacklist()
            except TokenError as exc:
                raise InvalidMobileSession() from exc
            device.last_seen_at = timezone.now()
            device.save(update_fields=["last_seen_at"])
            mark_seen(user)
            tokens = issue_mobile_tokens(user, device)

    if reused:
        record("auth.mobile_refresh_reuse", user=user, shop=user.shop_id, obj=device, request=request)
        raise InvalidMobileSession()
    return tokens


def logout(raw: str) -> None:
    """End this device's session. Invalid or expired tokens are ignored (logout always succeeds)."""
    try:
        payload = _decode(raw)
    except InvalidMobileSession:
        return
    with transaction.atomic():
        device = (
            MobileDevice.objects.select_for_update()
            .filter(
                pk=payload[DEVICE_CLAIM],
                user_id=payload.get("user_id"),
                generation=payload.get(DEVICE_GENERATION_CLAIM),
            )
            .first()
        )
        if device is not None and device.is_active:
            _revoke(device, "logout")


def revoke(device: MobileDevice, actor: User, request=None) -> None:
    """Sign a device out remotely (from "Active devices")."""
    with transaction.atomic():
        device = MobileDevice.objects.select_for_update().get(pk=device.pk)
        if device.is_active:
            _revoke(device, "revoked")
    record("auth.mobile_device_revoked", user=actor, shop=device.user.shop_id, obj=device, request=request)


def _revoke(device: MobileDevice, reason: str) -> None:
    device.generation += 1
    device.revoked_at = timezone.now()
    device.revoke_reason = reason
    device.save(update_fields=["generation", "revoked_at", "revoke_reason"])
