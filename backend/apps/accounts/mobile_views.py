from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import generics, serializers, status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.authentication import DEVICE_CLAIM
from apps.core.throttles import LoginIPThrottle, MobileRefreshThrottle

from . import mobile
from .models import MobileDevice
from .serializers import MeSerializer, MobileDeviceSerializer, MobileLoginSerializer, MobileRefreshSerializer

TokenPair = inline_serializer(
    "MobileTokenPair", {"access": serializers.CharField(), "refresh": serializers.CharField()}
)
MobileLoginResponse = inline_serializer(
    "MobileLoginResponse",
    {"access": serializers.CharField(), "refresh": serializers.CharField(), "user": MeSerializer()},
)


class MobileLoginView(APIView):
    authentication_classes: list = []
    permission_classes = [AllowAny]
    throttle_classes = [LoginIPThrottle]

    @extend_schema(request=MobileLoginSerializer, responses={200: MobileLoginResponse})
    def post(self, request):
        serializer = MobileLoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        user, _device, access, refresh = mobile.login(
            request,
            username=data["username"],
            password=data["password"],
            device_id=data["device_id"],
            device_name=data["device_name"],
            platform=data["platform"],
            app_version=data["app_version"],
        )
        return Response({"access": access, "refresh": refresh, "user": MeSerializer(user).data})


class MobileRefreshView(APIView):
    authentication_classes: list = []
    permission_classes = [AllowAny]
    throttle_classes = [MobileRefreshThrottle]

    @extend_schema(request=MobileRefreshSerializer, responses={200: TokenPair})
    def post(self, request):
        serializer = MobileRefreshSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        access, refresh = mobile.refresh(request, serializer.validated_data["refresh"])
        return Response({"access": access, "refresh": refresh})


class MobileLogoutView(APIView):
    authentication_classes: list = []
    permission_classes = [AllowAny]
    throttle_classes = [MobileRefreshThrottle]

    @extend_schema(request=MobileRefreshSerializer, responses={204: None})
    def post(self, request):
        serializer = MobileRefreshSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        mobile.logout(serializer.validated_data["refresh"])
        return Response(status=status.HTTP_204_NO_CONTENT)


def _current_device_id(request) -> str | None:
    token = getattr(request, "auth", None)
    return token.get(DEVICE_CLAIM) if token is not None else None


class MobileDeviceListView(generics.ListAPIView):
    """The signed-in user's own active mobile devices ("Active devices")."""

    serializer_class = MobileDeviceSerializer
    pagination_class = None

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return MobileDevice.objects.none()
        return MobileDevice.objects.filter(user=self.request.user, revoked_at__isnull=True).order_by(
            "-last_seen_at"
        )

    def get_serializer_context(self):
        return {**super().get_serializer_context(), "current_device_id": _current_device_id(self.request)}


class MobileDeviceRevokeView(APIView):
    @extend_schema(request=None, responses={204: None})
    def delete(self, request, pk):
        device = generics.get_object_or_404(MobileDevice, pk=pk, user=request.user)
        mobile.revoke(device, request.user, request=request)
        return Response(status=status.HTTP_204_NO_CONTENT)
