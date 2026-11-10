from rest_framework_simplejwt.tokens import RefreshToken

from apps.core.authentication import TOKEN_VERSION_CLAIM


def issue_tokens(user) -> tuple[str, str]:
    """Return (access, refresh). Both carry the user's current token_version."""
    refresh = RefreshToken.for_user(user)
    refresh[TOKEN_VERSION_CLAIM] = user.token_version
    return str(refresh.access_token), str(refresh)
