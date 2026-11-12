import django_filters
from django.db.models import Prefetch, Q
from django.http import HttpResponse
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.core.dates import day_end_exclusive, day_start
from apps.core.idempotency import idempotent
from apps.core.permissions import IsShopAdmin, IsShopStaff
from apps.core.phone import normalize_phone
from apps.core.search import text_contains

from . import services
from .models import Order, OrderItem, OrderSource, OrderStatus
from .receipt import build_receipt
from .serializers import (
    OrderCreateSerializer,
    OrderDetailSerializer,
    OrderEditSerializer,
    OrderListSerializer,
    PreviewInputSerializer,
    PreviewSerializer,
    ReturnBriefSerializer,
    ReturnCreateSerializer,
    ReturnPreviewInputSerializer,
    ReturnPreviewSerializer,
    StatusSerializer,
)


class OrderFilter(django_filters.FilterSet):
    status = django_filters.ChoiceFilter(choices=OrderStatus.choices)
    source = django_filters.ChoiceFilter(choices=OrderSource.choices)
    customer = django_filters.UUIDFilter(field_name="customer_id")
    agent = django_filters.UUIDFilter(field_name="created_by_id")
    date_from = django_filters.DateFilter(method="filter_date_from")
    date_to = django_filters.DateFilter(method="filter_date_to")
    search = django_filters.CharFilter(method="filter_search")

    class Meta:
        model = Order
        fields = ["status", "source"]

    def filter_date_from(self, queryset, name, value):
        return queryset.filter(created_at__gte=day_start(value))

    def filter_date_to(self, queryset, name, value):
        return queryset.filter(created_at__lt=day_end_exclusive(value))

    def filter_search(self, queryset, name, value):
        value = value.strip().lstrip("#")
        condition = text_contains("customer__name", value)
        if value.isdigit():
            condition |= Q(number=int(value))
        phone = normalize_phone(value)
        if phone:
            condition |= Q(customer__phone=phone)
        return queryset.filter(condition)


class OrderViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """Orders. SHOP_ADMIN: all orders, status changes, returns. AGENT: own orders only (others → 404)."""

    permission_classes = [IsShopStaff]
    filterset_class = OrderFilter
    filter_backends = [django_filters.rest_framework.DjangoFilterBackend]
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_permissions(self):
        if self.action in ("change_status", "create_return", "return_preview", "live"):
            return [IsShopAdmin()]
        return super().get_permissions()

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Order.objects.none()
        queryset = services.visible_orders(self.request.user).select_related("customer", "created_by")
        if self.action != "list":
            queryset = queryset.prefetch_related(
                Prefetch("items", queryset=OrderItem.objects.order_by("position")),
                "returns",
                "bonus_applications",
            )
        return queryset.order_by("-created_at")

    def get_serializer_class(self):
        return OrderListSerializer if self.action == "list" else OrderDetailSerializer

    def _detail(self, order, code=status.HTTP_200_OK):
        order = self.get_queryset().get(pk=order.pk)
        return Response(OrderDetailSerializer(order, context={"request": self.request}).data, status=code)

    @extend_schema(request=OrderCreateSerializer, responses={201: OrderDetailSerializer})
    @idempotent
    def create(self, request, *args, **kwargs):
        serializer = OrderCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        order = services.create_order(request.user, serializer.validated_data, request)
        return self._detail(order, status.HTTP_201_CREATED)

    @extend_schema(request=OrderEditSerializer, responses={200: OrderDetailSerializer})
    def partial_update(self, request, *args, **kwargs):
        order = self.get_object()
        serializer = OrderEditSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        order = services.edit_order(request.user, order.id, serializer.validated_data, request)
        return self._detail(order)

    def update(self, request, *args, **kwargs):
        if not kwargs.get("partial"):
            return self.http_method_not_allowed(request, *args, **kwargs)
        return super().update(request, *args, **kwargs)

    @extend_schema(request=PreviewInputSerializer, responses={200: PreviewSerializer})
    @action(detail=False, methods=["post"], filter_backends=[])
    def preview(self, request):
        serializer = PreviewInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        result = services.preview(request.user, data["items"], data.get("customer_id"))
        return Response(PreviewSerializer(result).data)

    @extend_schema(request=StatusSerializer, responses={200: OrderDetailSerializer})
    @action(detail=True, methods=["patch"], url_path="status")
    def change_status(self, request, pk=None):
        order = self.get_object()
        serializer = StatusSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        order = services.change_status(request.user, order.id, serializer.validated_data["status"], request)
        return self._detail(order)

    @extend_schema(request=ReturnPreviewInputSerializer, responses={200: ReturnPreviewSerializer})
    @action(detail=True, methods=["post"], url_path="returns/preview")
    def return_preview(self, request, pk=None):
        order = self.get_object()
        serializer = ReturnPreviewInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result = services.preview_return(request.user, order.id, serializer.validated_data["items"])
        return Response(ReturnPreviewSerializer(result).data)

    @extend_schema(request=ReturnCreateSerializer, responses={201: ReturnBriefSerializer})
    @action(detail=True, methods=["post"], url_path="returns")
    @idempotent
    def create_return(self, request, pk=None):
        order = self.get_object()
        serializer = ReturnCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        order_return = services.create_return(request.user, order.id, serializer.validated_data, request)
        return Response(ReturnBriefSerializer(order_return).data, status=status.HTTP_201_CREATED)

    @extend_schema(responses={(200, "application/pdf"): OpenApiTypes.BINARY})
    @action(detail=True, methods=["get"])
    def receipt(self, request, pk=None):
        order = self.get_object()
        response = HttpResponse(build_receipt(order), content_type="application/pdf")
        response["Content-Disposition"] = f'inline; filename="buyurtma-{order.number}.pdf"'
        return response

    @extend_schema(
        parameters=[OpenApiParameter("since", OpenApiTypes.DATETIME, required=True)],
        responses={200: OrderListSerializer(many=True)},
    )
    @action(detail=False, methods=["get"], filter_backends=[], pagination_class=None)
    def live(self, request):
        """Polling fallback: orders created after `since` (max 100)."""
        field = serializers.DateTimeField()
        try:
            since = field.to_internal_value(request.query_params.get("since", ""))
        except serializers.ValidationError as exc:
            raise serializers.ValidationError({"since": exc.detail}) from exc
        orders = self.get_queryset().filter(created_at__gt=since)[:100]
        return Response(OrderListSerializer(orders, many=True).data)
