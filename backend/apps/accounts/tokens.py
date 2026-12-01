from django.conf import settings
from rest_framework_simplejwt.tokens import RefreshToken

from apps.core.authentication import DEVICE_CLAIM, DEVICE_GENERATION_CLAIM, TOKEN_VERSION_CLAIM


def issue_tokens(user) -> tuple[str, str]:
    """Return (access, refresh). Both carry the user's current token_version."""
    refresh = RefreshToken.for_user(user)
    refresh[TOKEN_VERSION_CLAIM] = user.token_version
    return str(refresh.access_token), str(refresh)


class MobileRefreshToken(RefreshToken):
    """Longer-lived refresh token for the mobile app, always bound to one MobileDevice.

    The lifetime is a class attribute so the OutstandingToken row gets the real expiry: the blacklist
    (and with it refresh-reuse detection) must outlive the token itself.
    """

    lifetime = settings.MOBILE_REFRESH_TOKEN_LIFETIME


def issue_mobile_tokens(user, device) -> tuple[str, str]:
    refresh = MobileRefreshToken.for_user(user)
    refresh[TOKEN_VERSION_CLAIM] = user.token_version
    refresh[DEVICE_CLAIM] = str(device.pk)
    refresh[DEVICE_GENERATION_CLAIM] = device.generation
    # Claims set on the refresh token are copied into the access token it creates.
    return str(refresh.access_token), str(refresh)
