import django_filters
from django.db.models import Q
from drf_spectacular.utils import extend_schema
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.mixins import TenantViewSetMixin
from apps.core.pagination import LedgerCursorPagination
from apps.core.permissions import IsShopAdmin, IsShopStaff
from apps.core.phone import normalize_phone
from apps.core.roles import Role
from apps.debts.models import DebtEntry
from apps.debts.serializers import DebtEntrySerializer
from apps.debts.services import customer_debt_summary
from apps.orders.serializers import OrderListSerializer as CustomerOrderListSerializer
from apps.shops.models import Region

from . import services
from .models import Customer
from .serializers import (
    AgentCustomerSerializer,
    CustomerMapSerializer,
    CustomerSerializer,
    CustomerSummarySerializer,
    CustomerWriteSerializer,
)

MAP_LIMIT = 5000


class CustomerFilter(django_filters.FilterSet):
    has_debt = django_filters.BooleanFilter(method="filter_has_debt")
    has_advance = django_filters.BooleanFilter(method="filter_has_advance")
    has_location = django_filters.BooleanFilter(method="filter_has_location")
    is_active = django_filters.BooleanFilter()
    region = django_filters.ChoiceFilter(choices=Region.choices)
    phone = django_filters.CharFilter(method="filter_phone")

    class Meta:
        model = Customer
        fields = ["is_active", "region"]

    def filter_has_debt(self, queryset, name, value):
        return queryset.filter(balance__gt=0) if value else queryset.filter(balance__lte=0)

    def filter_has_advance(self, queryset, name, value):
        return queryset.filter(balance__lt=0) if value else queryset.filter(balance__gte=0)

    def filter_has_location(self, queryset, name, value):
        return queryset.filter(latitude__isnull=not value)

    def filter_phone(self, queryset, name, value):
        """Exact match on the normalized number (used for the duplicate-phone hint)."""
        normalized = normalize_phone(value)
        return queryset.filter(phone=normalized) if normalized else queryset.none()


class CustomerViewSet(
    TenantViewSetMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """Customers (CRM). SHOP_ADMIN: full; AGENT: list/retrieve/create active customers, no balances.

    No DELETE: deactivate with PATCH {"is_active": false} so history and debts stay intact.
    """

    queryset = Customer.objects.all()
    filterset_class = CustomerFilter
    search_fields = ["name", "phone", "telegram_username", "address"]
    ordering = ["name"]
    http_method_names = ["get", "post", "patch", "head", "options"]

    @property
    def is_admin(self) -> bool:
        return getattr(self.request.user, "role", None) == Role.SHOP_ADMIN

    @property
    def ordering_fields(self):
        base = ["name", "last_order_at", "created_at"]
        return [*base, "balance"] if self.is_admin else base

    def get_permissions(self):
        if self.action in ("partial_update", "update", "summary", "debt_entries", "orders"):
            return [IsShopAdmin()]
        return [IsShopStaff()]

    def get_queryset(self):
        queryset = super().get_queryset()
        return queryset if self.is_admin else queryset.filter(is_active=True)

    def get_serializer_class(self):
        return CustomerSerializer if self.is_admin else AgentCustomerSerializer

    @extend_schema(request=CustomerWriteSerializer, responses={201: CustomerSerializer})
    def create(self, request, *args, **kwargs):
        serializer = CustomerWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        if not self.is_admin:
            for field in services.ADMIN_ONLY_FIELDS:
                data.pop(field, None)
        # A new customer has no debt yet: a due date would be meaningless.
        data.pop("debt_due_date", None)
        customer = services.create_customer(request.user, data, request)
        return Response(self.get_serializer(customer).data, status=status.HTTP_201_CREATED)

    @extend_schema(request=CustomerWriteSerializer, responses={200: CustomerSerializer})
    def partial_update(self, request, *args, **kwargs):
        customer = self.get_object()
        serializer = CustomerWriteSerializer(customer, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        customer = services.update_customer(customer, dict(serializer.validated_data), request.user, request)
        return Response(self.get_serializer(customer).data)

    def update(self, request, *args, **kwargs):
        if not kwargs.get("partial"):
            return self.http_method_not_allowed(request, *args, **kwargs)
        return super().update(request, *args, **kwargs)

    @extend_schema(responses={200: CustomerSummarySerializer})
    @action(detail=True, methods=["get"])
    def summary(self, request, pk=None):
        customer = self.get_object()
        from apps.orders.services import customer_figures

        data = {
            **customer_figures(customer),
            "balance": customer.balance,
            "last_order_at": customer.last_order_at,
            **customer_debt_summary(customer),
        }
        return Response(CustomerSummarySerializer(data).data)

    @extend_schema(responses={200: DebtEntrySerializer(many=True)})
    @action(
        detail=True,
        methods=["get"],
        url_path="debt-entries",
        pagination_class=LedgerCursorPagination,
        filter_backends=[],
    )
    def debt_entries(self, request, pk=None):
        customer = self.get_object()
        entries = DebtEntry.objects.filter(shop_id=request.user.shop_id, customer=customer).select_related(
            "created_by"
        )
        page = self.paginate_queryset(entries)
        return self.get_paginated_response(DebtEntrySerializer(page, many=True).data)

    @extend_schema(responses={200: CustomerOrderListSerializer(many=True)})
    @action(detail=True, methods=["get"], filter_backends=[])
    def orders(self, request, pk=None):
        from apps.orders.models import Order

        customer = self.get_object()
        orders = (
            Order.objects.filter(shop_id=request.user.shop_id, customer=customer)
            .select_related("customer", "created_by")
            .order_by("-created_at")
        )
        page = self.paginate_queryset(orders)
        return self.get_paginated_response(CustomerOrderListSerializer(page, many=True).data)


class CustomerMapView(APIView):
    """Customers with coordinates for the shop map (no pagination, capped; optional bbox)."""

    permission_classes = [IsShopAdmin]

    @extend_schema(responses={200: CustomerMapSerializer(many=True)})
    def get(self, request):
        queryset = Customer.objects.filter(
            shop_id=request.user.shop_id, is_active=True, latitude__isnull=False
        ).only("id", "name", "phone", "latitude", "longitude", "balance")
        bbox = request.query_params.get("bbox")
        if bbox:
            try:
                min_lng, min_lat, max_lng, max_lat = (float(part) for part in bbox.split(","))
            except ValueError as exc:
                raise serializers.ValidationError({"bbox": ["minLng,minLat,maxLng,maxLat"]}) from exc
            queryset = queryset.filter(
                Q(
                    latitude__gte=min_lat,
                    latitude__lte=max_lat,
                    longitude__gte=min_lng,
                    longitude__lte=max_lng,
                )
            )
        return Response(CustomerMapSerializer(queryset[:MAP_LIMIT], many=True).data)
