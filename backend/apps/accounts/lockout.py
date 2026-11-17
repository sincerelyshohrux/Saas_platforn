"""Login lockout keyed by (username, IP).

- 5 failures for the same (username, IP) within 15 min → that pair is locked for 15 min (423).
- Locking per (username, IP) means an attacker cannot lock a real admin out from the admin's own IP.
- Distributed guessing (many IPs, one username): after 20 failures per username within an hour, every
  further attempt from an IP that has never signed in to that account must wait 30 s after the previous
  failure (423). IPs where the account signed in successfully during the last 30 days are exempt, so the
  real user is not slowed down by an attack.
- More than 50 failures per username per hour from any IPs → one audit entry per hour (alerting hook).
- A password reset clears all lockouts for the username by bumping a per-username generation counter
  (works with any cache backend, no key scanning).
"""

import hashlib

from django.conf import settings
from django.core.cache import cache


def _norm(username: str) -> str:
    return hashlib.sha256(username.strip().lower().encode()).hexdigest()[:32]


def _generation(user_hash: str) -> int:
    return cache.get(f"login:gen:{user_hash}", 0)


def _keys(username: str, ip: str | None) -> tuple[str, str]:
    user_hash = _norm(username)
    gen = _generation(user_hash)
    ident = ip or "unknown"
    return f"login:fail:{gen}:{user_hash}:{ident}", f"login:lock:{gen}:{user_hash}:{ident}"


def _user_keys(username: str, ip: str | None) -> tuple[str, str, str]:
    """(failures per username in the last hour, slowdown flag, "this IP has signed in here" flag)."""
    user_hash = _norm(username)
    gen = _generation(user_hash)
    return (
        f"login:userfail:{gen}:{user_hash}",
        f"login:slow:{gen}:{user_hash}",
        f"login:known:{user_hash}:{ip or 'unknown'}",
    )


def is_locked(username: str, ip: str | None) -> bool:
    _, lock_key = _keys(username, ip)
    return bool(cache.get(lock_key))


def is_slowed(username: str, ip: str | None) -> bool:
    """True while the username is under a distributed attack and this IP is not a known one."""
    _, slow_key, known_key = _user_keys(username, ip)
    return bool(cache.get(slow_key)) and not cache.get(known_key)


def register_failure(username: str, ip: str | None) -> tuple[bool, bool]:
    """Record a failed attempt. Returns (locked_now, username_alert)."""
    fail_key, lock_key = _keys(username, ip)
    window = settings.LOGIN_LOCKOUT_WINDOW_SECONDS
    cache.add(fail_key, 0, window)
    try:
        failures = cache.incr(fail_key)
    except ValueError:  # expired between add and incr
        cache.set(fail_key, 1, window)
        failures = 1

    locked_now = False
    if failures >= settings.LOGIN_LOCKOUT_MAX_FAILURES:
        cache.set(lock_key, 1, settings.LOGIN_LOCKOUT_SECONDS)
        cache.delete(fail_key)
        locked_now = True

    user_key, slow_key, _ = _user_keys(username, ip)
    cache.add(user_key, 0, 3600)
    try:
        user_failures = cache.incr(user_key)
    except ValueError:
        cache.set(user_key, 1, 3600)
        user_failures = 1
    if user_failures >= settings.LOGIN_USERNAME_SLOWDOWN_THRESHOLD:
        cache.set(slow_key, 1, settings.LOGIN_USERNAME_SLOWDOWN_SECONDS)
    username_alert = user_failures == settings.LOGIN_USERNAME_ALERT_THRESHOLD
    return locked_now, username_alert


def register_success(username: str, ip: str | None) -> None:
    fail_key, _ = _keys(username, ip)
    cache.delete(fail_key)
    _, _, known_key = _user_keys(username, ip)
    cache.set(known_key, 1, settings.LOGIN_KNOWN_IP_SECONDS)


def clear(username: str) -> None:
    """Remove every lockout for the username (all IPs)."""
    gen_key = f"login:gen:{_norm(username)}"
    cache.add(gen_key, 0, None)
    try:
        cache.incr(gen_key)
    except ValueError:
        cache.set(gen_key, 1, None)
