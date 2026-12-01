from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import AuthenticationFailed, InvalidToken
from rest_framework_simplejwt.settings import api_settings

TOKEN_VERSION_CLAIM = "tv"
# Mobile tokens only: the MobileDevice row id and its generation (see apps.accounts.models.MobileDevice).
DEVICE_CLAIM = "dev"
DEVICE_GENERATION_CLAIM = "dgen"


class TenantJWTAuthentication(JWTAuthentication):
    """JWT auth that loads the user together with the shop in ONE query and enforces token_version.

    Incrementing `User.token_version` (password change/reset, block) invalidates every issued token at once.
    """

    def get_user(self, validated_token):
        from apps.accounts.models import User

        try:
            user_id = validated_token[api_settings.USER_ID_CLAIM]
        except KeyError as exc:
            raise InvalidToken("Token contained no recognizable user identification") from exc

        user = User.objects.select_related("shop").filter(**{api_settings.USER_ID_FIELD: user_id}).first()
        if user is None:
            raise AuthenticationFailed("User not found", code="token_not_valid")
        if not user.is_active:
            raise AuthenticationFailed("User is inactive", code="token_not_valid")
        if validated_token.get(TOKEN_VERSION_CLAIM) != user.token_version:
            raise AuthenticationFailed("Token has been revoked", code="token_not_valid")
        device_id = validated_token.get(DEVICE_CLAIM)
        if device_id is not None and not device_token_is_current(user, device_id, validated_token):
            # Logged out, revoked from another device, or its refresh token was replayed.
            raise AuthenticationFailed("Device session has ended", code="token_not_valid")
        return user


def device_token_is_current(user, device_id, token) -> bool:
    from apps.accounts.models import MobileDevice

    return MobileDevice.objects.filter(
        pk=device_id,
        user=user,
        generation=token.get(DEVICE_GENERATION_CLAIM),
        revoked_at__isnull=True,
    ).exists()
