from rest_framework.throttling import SimpleRateThrottle, UserRateThrottle


class LoginIPThrottle(SimpleRateThrottle):
    """Per-IP limit on login attempts (independent of the per-username lockout)."""

    scope = "login_ip"

    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}


class UserBurstThrottle(UserRateThrottle):
    """Every authenticated request: short-window cap (a runaway client loop or a stolen token)."""

    scope = "user_burst"


class UserSustainedThrottle(UserRateThrottle):
    """Every authenticated request: hourly cap (bulk scraping of the catalog or the customer base)."""

    scope = "user_sustained"


class MobileRefreshThrottle(LoginIPThrottle):
    """Per-IP cap on mobile token refresh (unauthenticated endpoint, so no per-user throttle applies)."""

    scope = "mobile_refresh"
