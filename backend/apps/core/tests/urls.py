"""Test-only endpoints that exercise core building blocks."""

import time

from django.urls import include, path
from rest_framework import serializers, status, viewsets
from rest_framework.response import Response
from rest_framework.routers import SimpleRouter
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.core.errors import BusinessError
from apps.core.idempotency import idempotent
from apps.core.mixins import TenantViewSetMixin
from apps.core.money import m2
from apps.core.permissions import IsShopAdmin, IsSuperAdmin

CALLS = {"count": 0}


class EchoSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=5)
    items = serializers.ListField(child=serializers.DictField(), required=False)


class ValidateView(APIView):
    def post(self, request):
        serializer = EchoSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(serializer.data)


class StockErrorView(APIView):
    def post(self, request):
        raise BusinessError(
            "insufficient_stock",
            "Omborda yetarli mahsulot yo'q.",
            fields={"items": ["A1 Daftar: kerak 5, bor 2"]},
        )


class PingView(APIView):
    """Any active account. GET and POST to test subscription read-only mode."""

    def get(self, request):
        return Response({"ok": True})

    def post(self, request):
        return Response({"ok": True}, status=status.HTTP_201_CREATED)


class PasswordPendingAllowedView(APIView):
    allow_password_change_pending = True

    def get(self, request):
        return Response({"ok": True})


class AdminOnlyView(APIView):
    permission_classes = [IsSuperAdmin]

    def get(self, request):
        return Response({"ok": True})


class IdempotentView(APIView):
    permission_classes = [IsShopAdmin]

    @idempotent
    def post(self, request):
        CALLS["count"] += 1
        if request.data.get("sleep"):
            time.sleep(float(request.data["sleep"]))
        if request.data.get("fail"):
            raise BusinessError("insufficient_stock", "Yetarli emas.")
        return Response({"call": CALLS["count"], "total": m2("12500")}, status=status.HTTP_201_CREATED)


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["id", "username"]


class TenantUsersViewSet(TenantViewSetMixin, viewsets.ReadOnlyModelViewSet):
    queryset = User.objects.order_by("username")
    serializer_class = UserSerializer


router = SimpleRouter()
router.register("tenant-users", TenantUsersViewSet, basename="tenant-users")

urlpatterns = [
    path("t/validate/", ValidateView.as_view()),
    path("t/stock-error/", StockErrorView.as_view()),
    path("t/ping/", PingView.as_view()),
    path("t/pending-ok/", PasswordPendingAllowedView.as_view()),
    path("t/admin-only/", AdminOnlyView.as_view()),
    path("t/idempotent/", IdempotentView.as_view()),
    path("t/", include(router.urls)),
    path("", include("config.urls")),
]
