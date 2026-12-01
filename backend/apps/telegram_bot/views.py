import hmac
import io
import logging
import uuid

import segno
from django.conf import settings
from django.db.models import Q
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema
from rest_framework import generics, mixins, status, viewsets
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.audit.services import record
from apps.catalog.models import Category, Product
from apps.core.errors import BusinessError
from apps.core.idempotency import idempotent
from apps.core.pagination import StandardPagination
from apps.core.permissions import IsActiveAccount, IsCustomer, IsShopAdmin, IsSuperAdmin
from apps.core.roles import Role
from apps.core.search import text_contains
from apps.customers.models import Customer
from apps.orders import services as order_services
from apps.orders.models import Order
from apps.shops.models import Shop

from . import links, switch, tma
from .bot_api import is_configured
from .handlers import handle_update
from .initdata import InvalidInitData
from .language import chat_language
from .serializers import (
    AdminBotSerializer,
    InviteSerializer,
    LinkSerializer,
    SwitchSerializer,
    TelegramStatusSerializer,
    TmaAuthSerializer,
    TmaCategorySerializer,
    TmaMeSerializer,
    TmaOrderCreateSerializer,
    TmaOrderDetailSerializer,
    TmaOrderSerializer,
    TmaPreviewInputSerializer,
    TmaPreviewSerializer,
    TmaProductSerializer,
    TmaRefreshSerializer,
    TmaSessionSerializer,
    TmaTokensSerializer,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------------------------- webhook


class WebhookView(APIView):
    """Telegram → us. Authenticated by the secret in the path AND the secret-token header."""

    authentication_classes: list = []
    permission_classes = [AllowAny]
    throttle_classes: list = []

    @extend_schema(exclude=True)
    def post(self, request, secret: str):
        expected = settings.TELEGRAM_WEBHOOK_SECRET
        header = request.headers.get("X-Telegram-Bot-Api-Secret-Token", "")
        if (
            not expected
            or not hmac.compare_digest(secret.encode(), expected.encode())
            or not hmac.compare_digest(header.encode(), expected.encode())
        ):
            return Response(status=status.HTTP_403_FORBIDDEN)
        update = request.data if isinstance(request.data, dict) else {}
        try:
            handle_update(update)
        except Exception:  # noqa: BLE001 - always 200, or Telegram retries the same update forever
            logger.exception("telegram update %s failed", update.get("update_id"))
        return Response({"ok": True})


# ---------------------------------------------------------------------------------------------- staff link


class StaffTelegramPermission(IsActiveAccount):
    def has_permission(self, request, view) -> bool:
        return super().has_permission(request, view) and request.user.role in (
            Role.SUPER_ADMIN,  # the platform owner links to receive payment receipts
            Role.SHOP_ADMIN,
            Role.AGENT,
            Role.DRIVER,
        )


class TelegramLinkView(APIView):
    """The signed-in staff member's own Telegram link (notifications; live location for field staff)."""

    permission_classes = [StaffTelegramPermission]

    @extend_schema(responses=TelegramStatusSerializer)
    def get(self, request):
        return Response(
            {
                "linked": request.user.telegram_chat_id is not None,
                "configured": is_configured() and bool(settings.TELEGRAM_BOT_USERNAME),
                "bot_username": settings.TELEGRAM_BOT_USERNAME,
                "bot_enabled": switch.bot_enabled(),
                "shop_enabled": request.user.shop.telegram_enabled if request.user.shop_id else True,
            }
        )

    @extend_schema(request=None, responses={201: LinkSerializer})
    def post(self, request):
        if request.user.shop_id:
            switch.require_enabled(request.user.shop, BusinessError)
        elif not switch.bot_enabled():
            raise BusinessError("bot_paused", switch.MSG_BOT_PAUSED, status_code=409)
        url, expires_at = links.create_staff_link(request.user, request)
        return Response({"url": url, "expires_at": expires_at}, status=status.HTTP_201_CREATED)

    @extend_schema(responses={204: OpenApiResponse(description="Unlinked")})
    def delete(self, request):
        user = request.user
        if user.telegram_chat_id is not None:
            user.telegram_chat_id = None
            user.save(update_fields=["telegram_chat_id", "updated_at"])
            record("telegram.unlinked", user=user, obj=user, request=request)
        return Response(status=status.HTTP_204_NO_CONTENT)


# ------------------------------------------------------------------------------------------- invites


def _shop_customer(request, pk) -> Customer:
    return get_object_or_404(Customer, shop_id=request.user.shop_id, pk=pk)


class CustomerInviteView(APIView):
    """Shop admin ONLY: one-time Telegram invite for one existing customer (link + QR)."""

    permission_classes = [IsShopAdmin]

    @extend_schema(request=None, responses={201: InviteSerializer})
    def post(self, request, pk):
        customer = _shop_customer(request, pk)
        if not customer.is_active:
            raise BusinessError("customer_inactive", "Mijoz faol emas.")
        switch.require_enabled(request.user.shop, BusinessError)
        url, expires_at = links.create_invite(customer, request.user, request)
        buffer = io.BytesIO()
        # A standalone SVG document (with xmlns), so it also works as an <img> data URI or a download.
        segno.make(url, error="m").save(
            buffer, kind="svg", xmldecl=False, scale=6, border=2, dark="#0b1220", light="#ffffff"
        )
        qr = buffer.getvalue().decode()
        return Response({"url": url, "expires_at": expires_at, "qr_svg": qr}, status=status.HTTP_201_CREATED)


class CustomerTelegramView(APIView):
    permission_classes = [IsShopAdmin]

    @extend_schema(responses={204: OpenApiResponse(description="Telegram unlinked")})
    def delete(self, request, pk):
        customer = _shop_customer(request, pk)
        if customer.telegram_id is not None:
            tma.unlink_customer(customer, request.user, request)
        return Response(status=status.HTTP_204_NO_CONTENT)


# -------------------------------------------------------------------------------------------- switches


class ShopTelegramSwitchView(APIView):
    """Shop admin turns the bot off/on for their own shop only."""

    permission_classes = [IsShopAdmin]

    @extend_schema(request=SwitchSerializer, responses={200: SwitchSerializer})
    def post(self, request):
        serializer = SwitchSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        enabled = switch.set_shop_enabled(
            request.user.shop, serializer.validated_data["enabled"], request.user, request
        )
        return Response({"enabled": enabled})


class AdminTelegramView(APIView):
    """Super admin: the platform-wide bot switch (e.g. during updates)."""

    permission_classes = [IsSuperAdmin]

    def _state(self, enabled: bool) -> dict:
        return {
            "enabled": enabled,
            "configured": is_configured() and bool(settings.TELEGRAM_BOT_USERNAME),
            "bot_username": settings.TELEGRAM_BOT_USERNAME,
            "paused_shops": Shop.objects.filter(telegram_enabled=False, is_active=True).count(),
        }

    @extend_schema(responses={200: AdminBotSerializer})
    def get(self, request):
        return Response(self._state(switch.bot_enabled()))

    @extend_schema(request=SwitchSerializer, responses={200: AdminBotSerializer})
    def post(self, request):
        serializer = SwitchSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        enabled = switch.set_bot_enabled(serializer.validated_data["enabled"], request.user, request)
        return Response(self._state(enabled))


# ---------------------------------------------------------------------------------------------- Mini App


def _shop_data(shop) -> dict:
    return {"name": shop.name, "slug": shop.slug, "phone": shop.phone}


def _customer_data(customer) -> dict:
    return {
        "id": customer.id,
        "name": customer.name,
        "phone": customer.phone,
        "address": customer.address,
        "balance": customer.balance,
        "latitude": customer.latitude,
        "longitude": customer.longitude,
    }


class TmaAuthView(APIView):
    authentication_classes: list = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "tma_auth"

    @extend_schema(request=TmaAuthSerializer, responses={200: TmaSessionSerializer})
    def post(self, request):
        serializer = TmaAuthSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            user, customer = tma.authenticate(
                serializer.validated_data["init_data"], serializer.validated_data["shop"]
            )
        except InvalidInitData:
            from apps.core.errors import AccessDenied

            raise AccessDenied(
                "invalid_init_data", "Telegram ma'lumotlari tasdiqlanmadi. Mini ilovani qayta oching."
            ) from None
        access, refresh = tma.tma_tokens(user)
        session = {
            "access": access,
            "refresh": refresh,
            "shop": _shop_data(customer.shop),
            "customer": _customer_data(customer),
            "language": chat_language(customer.telegram_id),
        }
        return Response(TmaSessionSerializer(session).data)


class TmaRefreshView(APIView):
    authentication_classes: list = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "tma_auth"

    @extend_schema(request=TmaRefreshSerializer, responses={200: TmaTokensSerializer})
    def post(self, request):
        serializer = TmaRefreshSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        access, refresh = tma.refresh(serializer.validated_data["refresh"])
        return Response({"access": access, "refresh": refresh})


class TmaMeView(APIView):
    permission_classes = [IsCustomer]

    @extend_schema(responses=TmaMeSerializer)
    def get(self, request):
        customer = tma.customer_of(request.user)
        return Response(
            TmaMeSerializer({"shop": _shop_data(customer.shop), "customer": _customer_data(customer)}).data
        )


class TmaCategoryListView(generics.ListAPIView):
    permission_classes = [IsCustomer]
    serializer_class = TmaCategorySerializer
    pagination_class = None

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Category.objects.none()
        tma.customer_of(self.request.user)
        shop_id = self.request.user.shop_id
        used = Product.objects.filter(shop_id=shop_id, is_active=True).values("category_id")
        return Category.objects.filter(shop_id=shop_id, id__in=used).order_by("name")


class TmaProductListView(generics.ListAPIView):
    permission_classes = [IsCustomer]
    serializer_class = TmaProductSerializer
    pagination_class = StandardPagination

    @extend_schema(
        parameters=[
            OpenApiParameter("search", str, required=False),
            OpenApiParameter("category", str, required=False),
        ]
    )
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Product.objects.none()
        tma.customer_of(self.request.user)
        queryset = Product.objects.filter(shop_id=self.request.user.shop_id, is_active=True)
        search = (self.request.query_params.get("search") or "").strip()[:100]
        if search:
            queryset = queryset.filter(text_contains("name", search) | Q(code__icontains=search))
        category = self.request.query_params.get("category")
        if category:
            try:
                queryset = queryset.filter(category_id=uuid.UUID(category))
            except ValueError:
                return queryset.none()
        return queryset.order_by("name", "id")


class TmaPreviewView(APIView):
    permission_classes = [IsCustomer]

    @extend_schema(request=TmaPreviewInputSerializer, responses={200: TmaPreviewSerializer})
    def post(self, request):
        customer = tma.customer_of(request.user)
        serializer = TmaPreviewInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = order_services.preview(request.user, serializer.validated_data["items"], customer.id)
        return Response(TmaPreviewSerializer(data).data)


class TmaOrderViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    permission_classes = [IsCustomer]
    pagination_class = StandardPagination

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Order.objects.none()
        customer = tma.customer_of(self.request.user)
        return (
            order_services.visible_orders(self.request.user)
            .filter(customer=customer)
            .prefetch_related("items")
            .order_by("-created_at")
        )

    def get_serializer_class(self):
        return TmaOrderDetailSerializer if self.action == "retrieve" else TmaOrderSerializer

    @extend_schema(request=TmaOrderCreateSerializer, responses={201: TmaOrderDetailSerializer})
    @idempotent
    def create(self, request):
        customer = tma.customer_of(request.user)
        serializer = TmaOrderCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        order = order_services.create_telegram_order(request.user, customer, data, request)
        order = self.get_queryset().get(pk=order.pk)
        return Response(TmaOrderDetailSerializer(order).data, status=status.HTTP_201_CREATED)
