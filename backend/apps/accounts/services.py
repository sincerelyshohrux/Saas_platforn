from django.contrib.auth import authenticate
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.utils import timezone
from rest_framework import exceptions, status
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken

from apps.audit.services import record
from apps.core.errors import BusinessError
from apps.core.request import get_client_ip

from . import lockout
from .models import User
from .passwords import generate_temp_password
from .tokens import issue_tokens


def login(request, username: str, password: str) -> tuple[User, str, str]:
    """Authenticate with (username, IP) lockout. Returns (user, access, refresh)."""
    user = authenticate_credentials(request, username, password)
    access, refresh = issue_tokens(user)
    return user, access, refresh


def authenticate_credentials(request, username: str, password: str) -> User:
    """Password check shared by web and mobile login: lockout, slowdown, audit, last seen."""
    ip = get_client_ip(request)
    if lockout.is_locked(username, ip):
        raise BusinessError(
            "account_locked",
            "Juda ko'p noto'g'ri urinish. 15 daqiqadan keyin qayta urinib ko'ring.",
            status_code=status.HTTP_423_LOCKED,
        )

    if lockout.is_slowed(username, ip):
        raise BusinessError(
            "login_slowed",
            "Bu login'ga ko'p noto'g'ri urinish bo'ldi. 30 soniyadan keyin qayta urinib ko'ring.",
            status_code=status.HTTP_423_LOCKED,
        )

    # ModelBackend runs the hasher even for unknown usernames (no timing oracle) and rejects inactive users.
    user = authenticate(request, username=username, password=password)
    if user is None:
        locked_now, alert = lockout.register_failure(username, ip)
        if locked_now:
            record("auth.lockout", object_type="username", object_id=username[:64], request=request)
        if alert:
            record("auth.username_attack", object_type="username", object_id=username[:64], request=request)
        raise BusinessError("invalid_credentials", "Login yoki parol noto'g'ri.")

    lockout.register_success(username, ip)
    user = User.objects.select_related("shop").get(pk=user.pk)
    mark_seen(user)
    return user


def mark_seen(user: User) -> None:
    """`last_login` doubles as "last seen": set on sign-in and on each session refresh (~every 15 min)."""
    now = timezone.now()
    User.objects.filter(pk=user.pk).update(last_login=now)
    user.last_login = now


def blacklist_all_refresh_tokens(user: User) -> None:
    outstanding = OutstandingToken.objects.filter(user=user).exclude(blacklistedtoken__isnull=False)
    BlacklistedToken.objects.bulk_create(
        [BlacklistedToken(token=token) for token in outstanding], ignore_conflicts=True
    )


@transaction.atomic
def change_password(user: User, old_password: str, new_password: str, request=None) -> tuple[str, str]:
    """Change the password, end every other session and return a fresh (access, refresh) pair."""
    # of=("self",): Postgres cannot lock the nullable side of the shop outer join.
    user = User.objects.select_for_update(no_key=True, of=("self",)).select_related("shop").get(pk=user.pk)
    if not user.check_password(old_password):
        raise exceptions.ValidationError({"old_password": ["Joriy parol noto'g'ri."]})
    if old_password == new_password:
        raise exceptions.ValidationError({"new_password": ["Yangi parol eskisidan farq qilishi kerak."]})
    try:
        validate_password(new_password, user)
    except DjangoValidationError as exc:
        raise exceptions.ValidationError({"new_password": list(exc.messages)}) from exc

    user.set_password(new_password)
    user.must_change_password = False
    user.save(update_fields=["password", "must_change_password", "updated_at"])
    user.bump_token_version()
    blacklist_all_refresh_tokens(user)
    lockout.clear(user.username)
    record("auth.password_changed", user=user, obj=user, request=request)
    return issue_tokens(user)


@transaction.atomic
def reset_password(target: User, actor: User, request=None) -> str:
    """Issue a one-time temporary password. Returned once; only the hash is stored."""
    target = User.objects.select_for_update(no_key=True).get(pk=target.pk)
    temp_password = generate_temp_password()
    target.set_password(temp_password)
    target.must_change_password = True
    target.save(update_fields=["password", "must_change_password", "updated_at"])
    target.bump_token_version()
    blacklist_all_refresh_tokens(target)
    lockout.clear(target.username)
    record(
        "auth.password_reset",
        user=actor,
        shop=target.shop_id,
        obj=target,
        new={"username": target.username},
        request=request,
    )
    return temp_password


@transaction.atomic
def update_profile(user: User, data: dict, request=None) -> User:
    user = User.objects.select_for_update(no_key=True, of=("self",)).select_related("shop").get(pk=user.pk)
    old = {field: getattr(user, field) for field in data}
    for field, value in data.items():
        setattr(user, field, value)
    user.save(update_fields=[*data.keys(), "updated_at"])
    changed = {k: v for k, v in old.items() if getattr(user, k) != v}
    if changed:
        record(
            "auth.profile_updated",
            user=user,
            obj=user,
            old=changed,
            new={k: getattr(user, k) for k in changed},
            request=request,
        )
    return user
