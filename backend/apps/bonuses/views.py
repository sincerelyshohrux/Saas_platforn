import django_filters
from django.db.models import F
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.catalog.serializers import ImportUploadSerializer
from apps.core.dates import day_end_exclusive, day_start
from apps.core.permissions import IsShopAdmin

from . import services
from .models import BonusRule
from .serializers import (
    BonusRuleSerializer,
    BonusRuleWriteSerializer,
    BulkResultSerializer,
    BulkRulesSerializer,
    ReportRowSerializer,
    RuleImportResultSerializer,
    SimulateResultSerializer,
    SimulateSerializer,
)


class BonusRuleFilter(django_filters.FilterSet):
    archived = django_filters.BooleanFilter(field_name="is_archived")
    scope = django_filters.ChoiceFilter(
        choices=[("global", "global"), ("product", "product"), ("category", "category")],
        method="filter_scope",
    )
    category = django_filters.UUIDFilter(field_name="category_id")
    product = django_filters.UUIDFilter(field_name="product_id")

    class Meta:
        model = BonusRule
        fields = ["is_active"]

    def filter_scope(self, queryset, name, value):
        if value == "product":
            return queryset.filter(product__isnull=False)
        if value == "category":
            return queryset.filter(category__isnull=False)
        return queryset.filter(product__isnull=True, category__isnull=True)


class BonusRuleViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    """Bonus rules of the caller's shop. DELETE archives (rules are never deleted)."""

    permission_classes = [IsShopAdmin]
    serializer_class = BonusRuleSerializer
    filterset_class = BonusRuleFilter
    search_fields = ["product__name", "product__code", "category__name"]
    ordering_fields = ["buy_qty", "created_at"]
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return BonusRule.objects.none()
        return services.annotated_rules(self.request.user.shop_id).order_by(
            "is_archived",
            F("product__name").asc(nulls_first=True),
            F("category__name").asc(nulls_first=True),
            "buy_qty",
            "id",
        )

    def _respond(self, rule, code=status.HTTP_200_OK):
        rule = self.get_queryset().get(pk=rule.pk)
        return Response(BonusRuleSerializer(rule).data, status=code)

    @extend_schema(request=BonusRuleWriteSerializer, responses={201: BonusRuleSerializer})
    def create(self, request, *args, **kwargs):
        serializer = BonusRuleWriteSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        rule = services.create_rule(request.user, dict(serializer.validated_data), request)
        return self._respond(rule, status.HTTP_201_CREATED)

    @extend_schema(request=BonusRuleWriteSerializer, responses={200: BonusRuleSerializer})
    def partial_update(self, request, *args, **kwargs):
        rule = self.get_object()
        serializer = BonusRuleWriteSerializer(
            rule, data=request.data, partial=True, context={"request": request}
        )
        serializer.is_valid(raise_exception=True)
        # partial=True still fills defaults for absent boolean fields: keep only what the client sent.
        data = {
            k: v
            for k, v in serializer.validated_data.items()
            if k in request.data or k in ("product", "category")
        }
        rule = services.update_rule(request.user, rule.id, data, request)
        return self._respond(rule)

    def update(self, request, *args, **kwargs):
        if not kwargs.get("partial"):
            return self.http_method_not_allowed(request, *args, **kwargs)
        return super().update(request, *args, **kwargs)

    @extend_schema(responses={200: BonusRuleSerializer})
    def destroy(self, request, *args, **kwargs):
        rule = services.archive_rule(request.user, self.get_object().id, request)
        return self._respond(rule)

    @extend_schema(request=BulkRulesSerializer, responses={201: BulkResultSerializer})
    @action(detail=False, methods=["post"], filter_backends=[])
    def bulk(self, request):
        serializer = BulkRulesSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        result = services.bulk_create_rules(
            request.user,
            targets=data["targets"],
            tiers=data["tiers"],
            common={
                "budget_total": data.get("budget_total"),
                "starts_at": data.get("starts_at"),
                "ends_at": data.get("ends_at"),
                "is_active": data["is_active"],
            },
            replace=data["replace_existing"],
            request=request,
        )
        return Response(BulkResultSerializer(result).data, status=status.HTTP_201_CREATED)

    @extend_schema(
        request={"multipart/form-data": ImportUploadSerializer},
        responses={200: RuleImportResultSerializer},
    )
    @action(
        detail=False,
        methods=["post"],
        url_path="import",
        parser_classes=[MultiPartParser],
        filter_backends=[],
    )
    def import_rules(self, request):
        serializer = ImportUploadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result = services.import_rules(request.user, serializer.validated_data["file"], request=request)
        return Response(RuleImportResultSerializer(result).data)


class SimulateView(APIView):
    permission_classes = [IsShopAdmin]

    @extend_schema(request=SimulateSerializer, responses={200: SimulateResultSerializer})
    def post(self, request):
        serializer = SimulateSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        result = services.simulate(request.user.shop_id, data["product"], data["quantity"])
        return Response(SimulateResultSerializer(result).data)


class ReportQuerySerializer(serializers.Serializer):
    date_from = serializers.DateField(required=False)
    date_to = serializers.DateField(required=False)

    def validate(self, attrs):
        if attrs.get("date_from") and attrs.get("date_to") and attrs["date_from"] > attrs["date_to"]:
            raise serializers.ValidationError({"date_to": ["Tugash sanasi boshlanishidan oldin bo'lmasin."]})
        return attrs


class ReportView(APIView):
    permission_classes = [IsShopAdmin]

    @extend_schema(
        parameters=[
            OpenApiParameter("date_from", str, description="YYYY-MM-DD (Tashkent)"),
            OpenApiParameter("date_to", str, description="YYYY-MM-DD inclusive (Tashkent)"),
        ],
        responses={200: ReportRowSerializer(many=True)},
    )
    def get(self, request):
        query = ReportQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        date_from = query.validated_data.get("date_from")
        date_to = query.validated_data.get("date_to")
        rows = services.report(
            request.user.shop_id,
            day_start(date_from) if date_from else None,
            day_end_exclusive(date_to) if date_to else None,
        )
        return Response(ReportRowSerializer(rows, many=True).data)
