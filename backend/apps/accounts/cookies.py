from django.conf import settings

from apps.core.errors import AccessDenied

REQUIRED_HEADER = "X-Requested-With"
REQUIRED_VALUE = "XMLHttpRequest"


def set_refresh_cookie(response, refresh: str) -> None:
    response.set_cookie(
        settings.REFRESH_COOKIE_NAME,
        refresh,
        max_age=int(settings.SIMPLE_JWT["REFRESH_TOKEN_LIFETIME"].total_seconds()),
        path=settings.REFRESH_COOKIE_PATH,
        secure=settings.REFRESH_COOKIE_SECURE,
        httponly=True,
        samesite=settings.REFRESH_COOKIE_SAMESITE,
    )


def delete_refresh_cookie(response) -> None:
    response.delete_cookie(
        settings.REFRESH_COOKIE_NAME,
        path=settings.REFRESH_COOKIE_PATH,
        samesite=settings.REFRESH_COOKIE_SAMESITE,
    )


def get_refresh_cookie(request) -> str | None:
    return request.COOKIES.get(settings.REFRESH_COOKIE_NAME) or None


def require_ajax_header(request) -> None:
    """CSRF defense in depth for cookie-authenticated endpoints (a cross-site form cannot set it)."""
    if request.headers.get(REQUIRED_HEADER) != REQUIRED_VALUE:
        raise AccessDenied("permission_denied", "So'rov sarlavhasi yetishmaydi.")
