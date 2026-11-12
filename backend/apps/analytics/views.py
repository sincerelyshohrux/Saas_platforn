from datetime import timedelta

import django_filters
from django.core.cache import cache
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import generics
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.audit.models import AuditLog
from apps.core.dates import day_end_exclusive, day_start
from apps.core.pagination import LedgerCursorPagination
from apps.core.permissions import IsShopAdmin, IsSuperAdmin
from apps.shops.views import _shop_queryset

from . import services, shop_overview
from .serializers import (
    AuditLogSerializer,
    DailySerializer,
    ExpiringSerializer,
    MonthlySerializer,
    MonthQuerySerializer,
    OverviewSerializer,
    RangeQuerySerializer,
    ShopOverviewSerializer,
    SourceSerializer,
    SummarySerializer,
    TopCustomerSerializer,
    TopProductSerializer,
)

MONTH_PARAM = OpenApiParameter("month", str, description="YYYY-MM (Tashkent). Default: current month.")
LIMIT_PARAM = OpenApiParameter("limit", int, description="1–50, default 10")
OVERVIEW_CACHE_KEY = "admin:overview"


def _month_query(request) -> dict:
    query = MonthQuerySerializer(data=request.query_params)
    query.is_valid(raise_exception=True)
    return query.validated_data


class SummaryView(APIView):
    permission_classes = [IsShopAdmin]

    @extend_schema(parameters=[MONTH_PARAM], responses={200: SummarySerializer})
    def get(self, request):
        data = services.summary(request.user.shop_id, _month_query(request).get("month"))
        return Response(SummarySerializer(data).data)


class DailyView(APIView):
    permission_classes = [IsShopAdmin]

    @extend_schema(
        parameters=[OpenApiParameter("date_from", str), OpenApiParameter("date_to", str)],
        responses={200: DailySerializer(many=True)},
    )
    def get(self, request):
        query = RangeQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        end = query.validated_data.get("date_to") or services.today()
        start = query.validated_data.get("date_from") or end - timedelta(days=29)
        if (end - start).days > 366:
            start = end - timedelta(days=366)
        return Response(DailySerializer(services.daily(request.user.shop_id, start, end), many=True).data)


class MonthlyView(APIView):
    permission_classes = [IsShopAdmin]

    @extend_schema(
        parameters=[OpenApiParameter("months", int, description="1–24, default 12")],
        responses={200: MonthlySerializer(many=True)},
    )
    def get(self, request):
        try:
            months = min(24, max(1, int(request.query_params.get("months", 12))))
        except ValueError:
            months = 12
        return Response(MonthlySerializer(services.monthly(request.user.shop_id, months), many=True).data)


class TopProductsView(APIView):
    permission_classes = [IsShopAdmin]

    @extend_schema(parameters=[MONTH_PARAM, LIMIT_PARAM], responses={200: TopProductSerializer(many=True)})
    def get(self, request):
        query = _month_query(request)
        rows = services.top_products(request.user.shop_id, query.get("month"), query["limit"])
        return Response(TopProductSerializer(rows, many=True).data)


class TopCustomersView(APIView):
    permission_classes = [IsShopAdmin]

    @extend_schema(parameters=[MONTH_PARAM, LIMIT_PARAM], responses={200: TopCustomerSerializer(many=True)})
    def get(self, request):
        query = _month_query(request)
        rows = services.top_customers(request.user.shop_id, query.get("month"), query["limit"])
        return Response(TopCustomerSerializer(rows, many=True).data)


class SourcesView(APIView):
    permission_classes = [IsShopAdmin]

    @extend_schema(parameters=[MONTH_PARAM], responses={200: SourceSerializer(many=True)})
    def get(self, request):
        rows = services.sources(request.user.shop_id, _month_query(request).get("month"))
        return Response(SourceSerializer(rows, many=True).data)


class OverviewView(APIView):
    """Platform dashboard for the super admin (cached 60 s)."""

    permission_classes = [IsSuperAdmin]

    @extend_schema(responses={200: OverviewSerializer})
    def get(self, request):
        data = cache.get(OVERVIEW_CACHE_KEY)
        if data is None:
            data = OverviewSerializer(services.platform_overview()).data
            cache.set(OVERVIEW_CACHE_KEY, data, 60)
        return Response(data)


class ExpiringView(APIView):
    permission_classes = [IsSuperAdmin]

    @extend_schema(
        parameters=[OpenApiParameter("days", int, description="1–90, default 14")],
        responses={200: ExpiringSerializer(many=True)},
    )
    def get(self, request):
        try:
            days = min(90, max(1, int(request.query_params.get("days", 14))))
        except ValueError:
            days = 14
        return Response(ExpiringSerializer(services.expiring_shops(days), many=True).data)


class AuditLogFilter(django_filters.FilterSet):
    shop = django_filters.UUIDFilter(field_name="shop_id")
    user = django_filters.UUIDFilter(field_name="user_id")
    action = django_filters.CharFilter(method="filter_action")
    date_from = django_filters.DateFilter(method="filter_from")
    date_to = django_filters.DateFilter(method="filter_to")

    class Meta:
        model = AuditLog
        fields = ["shop", "user"]

    def filter_action(self, queryset, name, value):
        """Exact action ("order.created") or a family ("order.")."""
        value = value.strip()
        return (
            queryset.filter(action__startswith=value)
            if value.endswith(".")
            else queryset.filter(action=value)
        )

    def filter_from(self, queryset, name, value):
        return queryset.filter(created_at__gte=day_start(value))

    def filter_to(self, queryset, name, value):
        return queryset.filter(created_at__lt=day_end_exclusive(value))


class AuditLogView(generics.ListAPIView):
    permission_classes = [IsSuperAdmin]
    serializer_class = AuditLogSerializer
    pagination_class = LedgerCursorPagination
    filterset_class = AuditLogFilter
    filter_backends = [django_filters.rest_framework.DjangoFilterBackend]
    queryset = AuditLog.objects.select_related("user", "shop")


class AdminShopOverviewView(APIView):
    """Super admin: one shop's profile — turnover, profit, customers, debts, stock, staff, latest orders.

    Read-only; the activity feed is `/admin/audit-logs/?shop=<id>`.
    """

    permission_classes = [IsSuperAdmin]

    @extend_schema(parameters=[MONTH_PARAM], responses={200: ShopOverviewSerializer})
    def get(self, request, pk):
        shop = get_object_or_404(_shop_queryset(), pk=pk)
        data = shop_overview.overview(shop, _month_query(request).get("month"))
        data["shop"] = shop
        return Response(ShopOverviewSerializer(data).data)
