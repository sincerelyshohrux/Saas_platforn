from rest_framework import serializers

from apps.core.roles import Role
from apps.core.units import Unit, is_fractional

from .images import image_url
from .models import Category, ImportJob, Product
from .text_rules import code_error, name_error


class CategorySerializer(serializers.ModelSerializer):
    products_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = Category
        fields = ["id", "name", "products_count", "created_at"]
        read_only_fields = ["id", "products_count", "created_at"]

    def validate_name(self, value: str) -> str:
        value = " ".join(value.split())
        if not value:
            raise serializers.ValidationError("Nomi kiritilishi shart.")
        return value


class CategoryRefSerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ["id", "name"]
        read_only_fields = fields


class ProductSerializer(serializers.ModelSerializer):
    """Read shape. Agents never see cost_price (profit data is admin-only)."""

    image_url = serializers.SerializerMethodField()
    thumbnail_url = serializers.SerializerMethodField()
    is_low_stock = serializers.SerializerMethodField()
    category = CategoryRefSerializer(read_only=True, allow_null=True)

    class Meta:
        model = Product
        fields = [
            "id",
            "code",
            "name",
            "price",
            "cost_price",
            "unit",
            "stock",
            "min_stock",
            "is_low_stock",
            "image_url",
            "thumbnail_url",
            "category",
            "weight_kg",
            "exclude_from_global_bonus",
            "is_active",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def to_representation(self, instance):
        data = super().to_representation(instance)
        request = self.context.get("request")
        if request is not None and getattr(request.user, "role", None) != Role.SHOP_ADMIN:
            data.pop("cost_price", None)
        return data

    def get_image_url(self, product: Product) -> str | None:
        return image_url(product.image, self.context.get("request"))

    def get_thumbnail_url(self, product: Product) -> str | None:
        return image_url(product.thumbnail, self.context.get("request"))

    def get_is_low_stock(self, product: Product) -> bool:
        return product.min_stock > 0 and product.stock <= product.min_stock


class ProductWriteSerializer(serializers.Serializer):
    code = serializers.CharField(max_length=64)
    name = serializers.CharField(max_length=255)
    price = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=0)
    cost_price = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=0, required=False)
    unit = serializers.ChoiceField(choices=Unit.choices, required=False)
    min_stock = serializers.DecimalField(max_digits=14, decimal_places=3, min_value=0, required=False)
    category_id = serializers.UUIDField(required=False, allow_null=True)
    weight_kg = serializers.DecimalField(
        max_digits=10, decimal_places=3, min_value=0, max_value=100000, required=False, allow_null=True
    )
    exclude_from_global_bonus = serializers.BooleanField(required=False)
    is_active = serializers.BooleanField(required=False)

    def validate_code(self, value: str) -> str:
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Kod kiritilishi shart.")
        error = code_error(value)
        if error:
            raise serializers.ValidationError(error)
        return value

    def validate_name(self, value: str) -> str:
        value = " ".join(value.split())
        if not value:
            raise serializers.ValidationError("Nomi kiritilishi shart.")
        error = name_error(value)
        if error:
            raise serializers.ValidationError(error)
        return value

    def validate(self, attrs):
        unit = attrs.get("unit", getattr(self.instance, "unit", Unit.PIECE))
        min_stock = attrs.get("min_stock")
        if min_stock is not None and not is_fractional(unit) and min_stock != min_stock.to_integral_value():
            raise serializers.ValidationError({"min_stock": ["Bu birlik uchun butun son kiriting."]})
        return attrs


class BulkCategorySerializer(serializers.Serializer):
    product_ids = serializers.ListField(child=serializers.UUIDField(), min_length=1, max_length=1000)
    category_id = serializers.UUIDField(allow_null=True)


class ProductSearchSerializer(serializers.ModelSerializer):
    class Meta:
        model = Product
        fields = ["id", "code", "name", "unit", "stock", "price"]
        read_only_fields = fields


class CatalogStatsSerializer(serializers.Serializer):
    active_count = serializers.IntegerField()
    units_in_stock = serializers.DecimalField(max_digits=20, decimal_places=3)
    stock_value_at_cost = serializers.DecimalField(max_digits=20, decimal_places=2)
    out_of_stock_count = serializers.IntegerField()
    low_stock_count = serializers.IntegerField()


class ImportJobSerializer(serializers.ModelSerializer):
    job_id = serializers.UUIDField(source="id", read_only=True)
    errors_url = serializers.SerializerMethodField()
    skipped_rows = serializers.SerializerMethodField()

    class Meta:
        model = ImportJob
        fields = [
            "job_id",
            "status",
            "original_name",
            "total",
            "created",
            "updated",
            "skipped",
            "preview_rows",
            "skipped_rows",
            "errors_url",
            "error_message",
            "created_at",
            "finished_at",
        ]
        read_only_fields = fields

    def get_skipped_rows(self, job: ImportJob) -> list[dict]:
        """Rows that were NOT added, with the reason (first 500; the full list is in the error CSV)."""
        return job.errors[:SKIPPED_PREVIEW]

    def get_errors_url(self, job: ImportJob) -> str | None:
        # Relative to the API base (/api/v1/); the client downloads it as an authenticated blob.
        return f"products/import/{job.id}/errors/" if job.errors else None


SKIPPED_PREVIEW = 500


class ImportUploadSerializer(serializers.Serializer):
    file = serializers.FileField(allow_empty_file=False)
