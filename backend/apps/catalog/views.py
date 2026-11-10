import uuid

import django_filters
from django.db import transaction
from django.db.models import Count, F
from django.http import HttpResponse
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.mixins import TenantViewSetMixin
from apps.core.permissions import IsShopAdmin, ShopAdminWriteStaffRead
from apps.core.roles import Role

from . import images, services
from .importers.report import build_error_csv
from .models import Category, ImportJob, Product
from .serializers import (
    BulkCategorySerializer,
    CatalogStatsSerializer,
    CategorySerializer,
    ImportJobSerializer,
    ImportUploadSerializer,
    ProductSearchSerializer,
    ProductSerializer,
    ProductWriteSerializer,
)
from .tasks import process_import


class ProductFilter(django_filters.FilterSet):
    in_stock = django_filters.BooleanFilter(method="filter_in_stock")
    low_stock = django_filters.BooleanFilter(method="filter_low_stock")
    is_active = django_filters.BooleanFilter()
    unit = django_filters.CharFilter()
    category = django_filters.CharFilter(method="filter_category")

    class Meta:
        model = Product
        fields = ["is_active", "unit"]

    def filter_category(self, queryset, name, value):
        """A category id, or "none" for products without a category."""
        if value == "none":
            return queryset.filter(category__isnull=True)
        try:
            return queryset.filter(category_id=uuid.UUID(value))
        except ValueError:
            return queryset.none()

    def filter_in_stock(self, queryset, name, value):
        return queryset.filter(stock__gt=0) if value else queryset.filter(stock=0)

    def filter_low_stock(self, queryset, name, value):
        low = {"min_stock__gt": 0, "stock__lte": F("min_stock")}
        return queryset.filter(**low) if value else queryset.exclude(**low)


class ProductViewSet(
    TenantViewSetMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    """Products. SHOP_ADMIN full access, AGENT read-only (active products only, no cost price).

    DELETE deactivates (history, receipts and stock ledger must stay intact).
    """

    permission_classes = [ShopAdminWriteStaffRead]
    serializer_class = ProductSerializer
    queryset = Product.objects.select_related("category")
    filterset_class = ProductFilter
    search_fields = ["code", "name"]
    ordering_fields = ["code", "name", "price", "stock", "created_at"]
    ordering = ["code"]
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_queryset(self):
        queryset = super().get_queryset()
        if self.request.user.role != Role.SHOP_ADMIN:
            queryset = queryset.filter(is_active=True)
        return queryset

    @extend_schema(request=ProductWriteSerializer, responses={201: ProductSerializer})
    def create(self, request, *args, **kwargs):
        serializer = ProductWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = self._with_category(serializer.validated_data)
        product = services.create_product(request.user, data, request)
        return Response(self.get_serializer(product).data, status=status.HTTP_201_CREATED)

    @extend_schema(request=ProductWriteSerializer, responses={200: ProductSerializer})
    def partial_update(self, request, *args, **kwargs):
        product = self.get_object()
        serializer = ProductWriteSerializer(product, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        data = self._with_category(serializer.validated_data)
        product = services.update_product(product, data, request.user, request)
        return Response(self.get_serializer(product).data)

    def _with_category(self, validated: dict) -> dict:
        data = dict(validated)
        if "category_id" in data:
            data["category"] = services.resolve_category(self.request.user.shop_id, data.pop("category_id"))
        return data

    def update(self, request, *args, **kwargs):
        if not kwargs.get("partial"):
            return self.http_method_not_allowed(request, *args, **kwargs)
        return super().update(request, *args, **kwargs)

    @extend_schema(
        request=BulkCategorySerializer,
        responses={200: inline_serializer("BulkCategoryResult", {"updated": serializers.IntegerField()})},
    )
    @action(
        detail=False,
        methods=["post"],
        url_path="bulk-category",
        permission_classes=[IsShopAdmin],
        filter_backends=[],
    )
    def bulk_category(self, request):
        serializer = BulkCategorySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        category = services.resolve_category(request.user.shop_id, data["category_id"])
        updated = services.bulk_set_category(request.user, data["product_ids"], category, request)
        return Response({"updated": updated})

    def destroy(self, request, *args, **kwargs):
        services.set_active(self.get_object(), False, request.user, request)
        return Response(status=status.HTTP_204_NO_CONTENT)

    @extend_schema(responses={200: ProductSearchSerializer(many=True)})
    @action(detail=False, methods=["get"], pagination_class=None, filter_backends=[])
    def search(self, request):
        products = services.search_products(request.user.shop_id, request.query_params.get("q", ""))
        return Response(ProductSearchSerializer(products, many=True).data)

    @extend_schema(responses={200: CatalogStatsSerializer})
    @action(detail=False, methods=["get"], permission_classes=[IsShopAdmin], filter_backends=[])
    def stats(self, request):
        return Response(CatalogStatsSerializer(services.catalog_stats(request.user.shop_id)).data)

    @extend_schema(
        request={
            "multipart/form-data": inline_serializer("ImageUpload", {"image": serializers.ImageField()})
        },
        responses={200: ProductSerializer},
    )
    @action(detail=True, methods=["post", "delete"], parser_classes=[MultiPartParser])
    def image(self, request, pk=None):
        product = self.get_object()
        if request.method == "DELETE":
            old = [product.image, product.thumbnail]
            product.image = product.thumbnail = ""
            product.save(update_fields=["image", "thumbnail", "updated_at"])
            images.delete_files(old)
            return Response(self.get_serializer(product).data)
        upload = request.FILES.get("image")
        if upload is None:
            raise serializers.ValidationError({"image": ["Rasm faylini tanlang."]})
        images.save_product_images(product, upload)
        return Response(self.get_serializer(product).data)


class ImportCreateView(APIView):
    permission_classes = [IsShopAdmin]
    parser_classes = [MultiPartParser]

    @extend_schema(
        request={"multipart/form-data": ImportUploadSerializer},
        responses={202: inline_serializer("ImportAccepted", {"job_id": serializers.UUIDField()})},
    )
    def post(self, request):
        serializer = ImportUploadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        job = services.create_import_job(request.user, serializer.validated_data["file"])
        transaction.on_commit(lambda: process_import.delay(str(job.id)))
        return Response({"job_id": str(job.id)}, status=status.HTTP_202_ACCEPTED)


class ImportJobView(APIView):
    permission_classes = [IsShopAdmin]

    def _job(self, request, job_id) -> ImportJob:
        job = ImportJob.objects.filter(shop_id=request.user.shop_id, pk=job_id).first()
        if job is None:
            from rest_framework.exceptions import NotFound

            raise NotFound()
        return job

    @extend_schema(responses={200: ImportJobSerializer})
    def get(self, request, job_id):
        return Response(ImportJobSerializer(self._job(request, job_id)).data)


class ImportErrorsView(ImportJobView):
    @extend_schema(responses={(200, "text/csv"): bytes})
    def get(self, request, job_id):
        job = self._job(request, job_id)
        response = HttpResponse(build_error_csv(job.errors), content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = f'attachment; filename="import-xatolar-{str(job.id)[:8]}.csv"'
        return response


class CategoryViewSet(
    TenantViewSetMixin,
    mixins.ListModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    """Product categories. Shop staff read, shop admin writes. Small list: not paginated."""

    permission_classes = [ShopAdminWriteStaffRead]
    serializer_class = CategorySerializer
    queryset = Category.objects.all()
    pagination_class = None
    filter_backends = []
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_queryset(self):
        return super().get_queryset().annotate(products_count=Count("products")).order_by("name")

    def perform_create(self, serializer):
        serializer.instance = services.create_category(
            self.request.user, serializer.validated_data["name"], self.request
        )

    def perform_update(self, serializer):
        serializer.instance = services.rename_category(
            serializer.instance, serializer.validated_data["name"], self.request.user, self.request
        )

    def update(self, request, *args, **kwargs):
        if not kwargs.get("partial"):
            return self.http_method_not_allowed(request, *args, **kwargs)
        return super().update(request, *args, **kwargs)

    def perform_destroy(self, instance):
        services.delete_category(instance, self.request.user, self.request)
