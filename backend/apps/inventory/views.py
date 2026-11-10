import django_filters
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.dates import day_end_exclusive, day_start
from apps.core.idempotency import idempotent
from apps.core.mixins import TenantViewSetMixin
from apps.core.money import qty_str
from apps.core.pagination import LedgerCursorPagination
from apps.core.permissions import IsShopAdmin

from . import services
from .models import MovementKind, StockMovement
from .serializers import StockAddSerializer, StockAdjustSerializer, StockMovementSerializer

StockResponse = inline_serializer(
    "StockResponse", {"product_id": serializers.UUIDField(), "stock": serializers.CharField()}
)


def _stock_response(product) -> Response:
    return Response(
        {"product_id": str(product.id), "stock": qty_str(product.stock)}, status=status.HTTP_201_CREATED
    )


class StockAddView(APIView):
    permission_classes = [IsShopAdmin]

    @extend_schema(request=StockAddSerializer, responses={201: StockResponse})
    @idempotent
    def post(self, request):
        serializer = StockAddSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        product = services.add_stock(
            request.user, data["product_id"], data["quantity"], data.get("note", ""), request=request
        )
        return _stock_response(product)


class StockAdjustView(APIView):
    permission_classes = [IsShopAdmin]

    @extend_schema(request=StockAdjustSerializer, responses={201: StockResponse})
    @idempotent
    def post(self, request):
        serializer = StockAdjustSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        product = services.adjust_stock(
            request.user, data["product_id"], data["quantity"], data["reason"], request=request
        )
        return _stock_response(product)


class StockMovementFilter(django_filters.FilterSet):
    product = django_filters.UUIDFilter(field_name="product_id")  # plain UUID: never validates across tenants
    kind = django_filters.ChoiceFilter(choices=MovementKind.choices)
    date_from = django_filters.DateFilter(method="filter_date_from")
    date_to = django_filters.DateFilter(method="filter_date_to")

    class Meta:
        model = StockMovement
        fields = ["product", "kind"]

    def filter_date_from(self, queryset, name, value):
        return queryset.filter(created_at__gte=day_start(value))

    def filter_date_to(self, queryset, name, value):
        return queryset.filter(created_at__lt=day_end_exclusive(value))


class StockMovementViewSet(TenantViewSetMixin, mixins.ListModelMixin, viewsets.GenericViewSet):
    permission_classes = [IsShopAdmin]
    serializer_class = StockMovementSerializer
    queryset = StockMovement.objects.select_related("product", "created_by")
    pagination_class = LedgerCursorPagination
    filterset_class = StockMovementFilter
    filter_backends = [django_filters.rest_framework.DjangoFilterBackend]
