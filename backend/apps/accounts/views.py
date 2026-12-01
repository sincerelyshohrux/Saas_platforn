import contextlib

from django.db import transaction
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers, status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken

from apps.core.authentication import DEVICE_CLAIM, TOKEN_VERSION_CLAIM
from apps.core.throttles import LoginIPThrottle

from . import services
from .cookies import delete_refresh_cookie, get_refresh_cookie, require_ajax_header, set_refresh_cookie
from .models import User
from .serializers import ChangePasswordSerializer, LoginSerializer, MeSerializer, ProfileUpdateSerializer
from .tokens import issue_tokens

AccessResponse = inline_serializer("AccessResponse", {"access": serializers.CharField()})
LoginResponse = inline_serializer(
    "LoginResponse", {"access": serializers.CharField(), "user": MeSerializer()}
)


def _invalid_session(detail: str = "Sessiya muddati tugagan. Qaytadan kiring.") -> Response:
    response = Response({"code": "token_not_valid", "detail": detail}, status=status.HTTP_401_UNAUTHORIZED)
    delete_refresh_cookie(response)
    return response


class LoginView(APIView):
    authentication_classes: list = []
    permission_classes = [AllowAny]
    throttle_classes = [LoginIPThrottle]

    @extend_schema(request=LoginSerializer, responses={200: LoginResponse})
    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user, access, refresh = services.login(
            request, serializer.validated_data["username"], serializer.validated_data["password"]
        )
        response = Response({"access": access, "user": MeSerializer(user).data})
        set_refresh_cookie(response, refresh)
        return response


class RefreshView(APIView):
    """Rotate the refresh cookie and return a new access token."""

    authentication_classes: list = []
    permission_classes = [AllowAny]

    @extend_schema(request=None, responses={200: AccessResponse})
    def post(self, request):
        require_ajax_header(request)
        raw = get_refresh_cookie(request)
        if not raw:
            return _invalid_session()
        try:
            token = RefreshToken(raw)  # verifies signature, expiry and blacklist
        except TokenError:
            return _invalid_session()
        if token.get(DEVICE_CLAIM) is not None:
            # A mobile token must go through /auth/mobile/refresh/ (device generation, reuse detection).
            return _invalid_session()

        with transaction.atomic():
            user = User.objects.select_related("shop").filter(pk=token.get("user_id")).first()
            if user is None or not user.is_active or token.get(TOKEN_VERSION_CLAIM) != user.token_version:
                return _invalid_session()
            try:
                token.blacklist()
            except TokenError:
                return _invalid_session()
            services.mark_seen(user)
            access, refresh = issue_tokens(user)

        response = Response({"access": access})
        set_refresh_cookie(response, refresh)
        return response


class LogoutView(APIView):
    authentication_classes: list = []
    permission_classes = [AllowAny]

    @extend_schema(request=None, responses={204: None})
    def post(self, request):
        require_ajax_header(request)
        raw = get_refresh_cookie(request)
        if raw:
            # Already invalid: logging out is still a success.
            with contextlib.suppress(TokenError):
                RefreshToken(raw).blacklist()
        response = Response(status=status.HTTP_204_NO_CONTENT)
        delete_refresh_cookie(response)
        return response


class MeView(APIView):
    allow_password_change_pending = True
    allow_shop_blocked = True
    allow_subscription_expired = True

    @extend_schema(responses={200: MeSerializer})
    def get(self, request):
        return Response(MeSerializer(request.user).data)

    @extend_schema(request=ProfileUpdateSerializer, responses={200: MeSerializer})
    def patch(self, request):
        serializer = ProfileUpdateSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        user = services.update_profile(request.user, serializer.validated_data, request=request)
        return Response(MeSerializer(user).data)


class ChangePasswordView(APIView):
    allow_password_change_pending = True

    @extend_schema(request=ChangePasswordSerializer, responses={200: AccessResponse})
    def post(self, request):
        serializer = ChangePasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        access, refresh = services.change_password(
            request.user,
            serializer.validated_data["old_password"],
            serializer.validated_data["new_password"],
            request=request,
        )
        response = Response({"access": access})
        set_refresh_cookie(response, refresh)
        return response
