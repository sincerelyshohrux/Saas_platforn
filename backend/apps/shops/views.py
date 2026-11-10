from django.core.cache import cache
from django.db.models import Prefetch
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import User
from apps.core.permissions import IsShopAdmin, IsShopStaff, IsSuperAdmin
from apps.core.roles import Role

from . import services
from .filters import ShopFilter, SubscriptionPaymentFilter
from .models import PlatformPricing, Shop, SubscriptionPayment
from .pricing import all_quotes
from .serializers import (
    GiftDaysSerializer,
    PricingSerializer,
    ShopCreateSerializer,
    ShopMapSerializer,
    ShopSerializer,
    ShopSettingsSerializer,
    ShopSettingsUpdateSerializer,
    ShopSubscriptionSerializer,
    ShopUpdateSerializer,
    SubscriptionExtendSerializer,
    SubscriptionPaymentSerializer,
    days_left,
    subscription_status,
)

TempPasswordResponse = inline_serializer("TempPasswordResponse", {"temp_password": serializers.CharField()})
ShopCreateResponse = inline_serializer(
    "ShopCreateResponse", {"shop": ShopSerializer(), "temp_password": serializers.CharField()}
)
ToggleResponse = inline_serializer("ToggleActiveResponse", {"is_active": serializers.BooleanField()})

MAP_CACHE_SECONDS = 300


def _shop_queryset():
    admins = User.objects.filter(role=Role.SHOP_ADMIN).order_by("created_at")
    return Shop.objects.prefetch_related(Prefetch("users", queryset=admins, to_attr="admins"))


class AdminShopViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """Super admin shop management. No DELETE: shops are blocked, never removed."""

    permission_classes = [IsSuperAdmin]
    serializer_class = ShopSerializer
    filterset_class = ShopFilter
    search_fields = ["name", "slug", "phone", "users__username"]
    ordering_fields = ["name", "created_at", "plan_expires_at", "region"]
    ordering = ["-created_at"]
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_queryset(self):
        return _shop_queryset()

    @extend_schema(request=ShopCreateSerializer, responses={201: ShopCreateResponse})
    def create(self, request, *args, **kwargs):
        serializer = ShopCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        shop, _admin, temp_password = services.create_shop(request.user, serializer.validated_data, request)
        shop = _shop_queryset().get(pk=shop.pk)
        return Response(
            {"shop": ShopSerializer(shop).data, "temp_password": temp_password},
            status=status.HTTP_201_CREATED,
        )

    @extend_schema(request=ShopUpdateSerializer, responses={200: ShopSerializer})
    def partial_update(self, request, *args, **kwargs):
        shop = self.get_object()
        serializer = ShopUpdateSerializer(shop, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        services.update_shop(shop, serializer.validated_data, request.user, request)
        return Response(ShopSerializer(_shop_queryset().get(pk=shop.pk)).data)

    def update(self, request, *args, **kwargs):
        if not kwargs.get("partial"):
            return self.http_method_not_allowed(request, *args, **kwargs)
        return super().update(request, *args, **kwargs)

    @extend_schema(request=None, responses={200: TempPasswordResponse})
    @action(detail=True, methods=["post"], url_path="reset-password")
    def reset_password(self, request, pk=None):
        shop = self.get_object()
        temp_password = services.reset_shop_admin_password(shop, request.user, request)
        return Response({"temp_password": temp_password})

    @extend_schema(request=None, responses={200: ToggleResponse})
    @action(detail=True, methods=["post"], url_path="toggle-active")
    def toggle_active(self, request, pk=None):
        shop = services.toggle_active(self.get_object(), request.user, request)
        return Response({"is_active": shop.is_active})

    @extend_schema(request=SubscriptionExtendSerializer, responses={200: ShopSerializer})
    @action(detail=True, methods=["post"])
    def subscription(self, request, pk=None):
        shop = self.get_object()
        serializer = SubscriptionExtendSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        services.extend_subscription(
            shop,
            period=data["period"],
            amount=data.get("amount"),
            method=data.get("method", ""),
            note=data.get("note", ""),
            actor=request.user,
            request=request,
        )
        return Response(ShopSerializer(_shop_queryset().get(pk=shop.pk)).data)

    @extend_schema(request=GiftDaysSerializer, responses={200: ShopSerializer})
    @action(detail=True, methods=["post"], url_path="gift-days")
    def gift_days(self, request, pk=None):
        shop = self.get_object()
        serializer = GiftDaysSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        services.gift_days(
            shop,
            days=serializer.validated_data["days"],
            note=serializer.validated_data.get("note", ""),
            actor=request.user,
            request=request,
        )
        return Response(ShopSerializer(_shop_queryset().get(pk=shop.pk)).data)

    @extend_schema(responses={200: ShopMapSerializer(many=True)})
    @action(detail=False, methods=["get"], pagination_class=None, filterset_class=None)
    def map(self, request):
        data = cache.get(services.MAP_CACHE_KEY)
        if data is None:
            shops = Shop.objects.filter(latitude__isnull=False, longitude__isnull=False).only(
                "id", "name", "latitude", "longitude", "region", "is_active"
            )
            data = ShopMapSerializer(shops, many=True).data
            cache.set(services.MAP_CACHE_KEY, data, MAP_CACHE_SECONDS)
        return Response(data)


class SubscriptionPaymentViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    permission_classes = [IsSuperAdmin]
    serializer_class = SubscriptionPaymentSerializer
    filterset_class = SubscriptionPaymentFilter
    search_fields = ["shop__name", "shop__slug"]
    ordering_fields = ["paid_at", "amount"]
    ordering = ["-paid_at"]
    queryset = SubscriptionPayment.objects.select_related("shop", "created_by")


class ShopSettingsView(APIView):
    """GET: any shop staff (read). PATCH: shop admin only (contact data and location)."""

    def get_permissions(self):
        return [IsShopAdmin()] if self.request.method == "PATCH" else [IsShopStaff()]

    @extend_schema(responses={200: ShopSettingsSerializer})
    def get(self, request):
        return Response(ShopSettingsSerializer(request.user.shop).data)

    @extend_schema(request=ShopSettingsUpdateSerializer, responses={200: ShopSettingsSerializer})
    def patch(self, request):
        shop = request.user.shop
        serializer = ShopSettingsUpdateSerializer(shop, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        shop = services.update_shop(shop, serializer.validated_data, request.user, request)
        return Response(ShopSettingsSerializer(shop).data)


class PricingView(APIView):
    """Platform price list (super admin): monthly price + discounts for 3 / 6 / 12 months."""

    permission_classes = [IsSuperAdmin]

    @extend_schema(responses={200: PricingSerializer})
    def get(self, request):
        return Response(PricingSerializer(PlatformPricing.current()).data)

    @extend_schema(request=PricingSerializer, responses={200: PricingSerializer})
    def patch(self, request):
        serializer = PricingSerializer(PlatformPricing.current(), data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        current = services.update_pricing(dict(serializer.validated_data), request.user, request)
        return Response(PricingSerializer(current).data)


class ShopSubscriptionView(APIView):
    """Shop admin: own subscription end, offers with discounts and payment history."""

    permission_classes = [IsShopAdmin]

    @extend_schema(responses={200: ShopSubscriptionSerializer})
    def get(self, request):
        shop = request.user.shop
        data = {
            "plan_expires_at": shop.plan_expires_at,
            "status": subscription_status(shop),
            "days_left": days_left(shop),
            "quotes": all_quotes(PlatformPricing.current()),
            "payments": SubscriptionPayment.objects.filter(shop=shop).order_by("-paid_at")[:12],
        }
        return Response(ShopSubscriptionSerializer(data).data)
