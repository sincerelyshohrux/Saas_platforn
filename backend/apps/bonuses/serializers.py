from decimal import Decimal

from rest_framework import serializers
from rest_framework.exceptions import NotFound

from apps.catalog.models import Category, Product
from apps.catalog.serializers import CategoryRefSerializer
from apps.core.units import QUANTITY_MAX, is_fractional

from . import services
from .models import BonusRule

QTY_MIN = Decimal("0.001")
BUDGET_MAX = Decimal("100000000")
WHOLE_ERROR = "Butun son bo'lishi kerak."


def _quantity(**kwargs):
    return serializers.DecimalField(
        max_digits=12, decimal_places=3, min_value=QTY_MIN, max_value=QUANTITY_MAX, **kwargs
    )


class RuleProductSerializer(serializers.ModelSerializer):
    class Meta:
        model = Product
        fields = ["id", "code", "name", "unit", "is_active"]
        read_only_fields = fields


class BonusRuleSerializer(serializers.ModelSerializer):
    product = RuleProductSerializer(read_only=True, allow_null=True)
    category = CategoryRefSerializer(read_only=True, allow_null=True)
    status = serializers.SerializerMethodField()
    budget_remaining = serializers.SerializerMethodField()
    applications_count = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = BonusRule
        fields = [
            "id",
            "product",
            "category",
            "buy_qty",
            "bonus_qty",
            "is_repeatable",
            "budget_total",
            "budget_used",
            "budget_remaining",
            "starts_at",
            "ends_at",
            "is_active",
            "is_archived",
            "status",
            "applications_count",
            "created_at",
        ]
        read_only_fields = fields

    def get_status(self, rule: BonusRule) -> str:
        return services.rule_status(rule)

    def get_budget_remaining(self, rule: BonusRule) -> Decimal | None:
        remaining = services.budget_remaining(rule)
        return None if remaining is None else f"{remaining:.3f}"


def _resolve_product(user, product_id) -> Product | None:
    if product_id is None:
        return None
    product = Product.objects.filter(shop_id=user.shop_id, id=product_id).first()
    if product is None:
        raise NotFound()
    return product


def _resolve_category(user, category_id) -> Category | None:
    if category_id is None:
        return None
    category = Category.objects.filter(shop_id=user.shop_id, id=category_id).first()
    if category is None:
        raise NotFound()
    return category


def _whole(value: Decimal | None) -> bool:
    return value is None or value == value.to_integral_value()


class BonusRuleWriteSerializer(serializers.Serializer):
    product_id = serializers.UUIDField(required=False, allow_null=True)
    category_id = serializers.UUIDField(required=False, allow_null=True)
    buy_qty = _quantity()
    bonus_qty = _quantity()
    is_repeatable = serializers.BooleanField(required=False, default=True)
    budget_total = serializers.DecimalField(
        max_digits=12,
        decimal_places=3,
        min_value=QTY_MIN,
        max_value=BUDGET_MAX,
        required=False,
        allow_null=True,
    )
    starts_at = serializers.DateTimeField(required=False, allow_null=True)
    ends_at = serializers.DateTimeField(required=False, allow_null=True)
    is_active = serializers.BooleanField(required=False, default=True)

    def validate(self, attrs):
        user = self.context["request"].user
        instance: BonusRule | None = self.instance
        if "product_id" in attrs:
            attrs["product"] = _resolve_product(user, attrs.pop("product_id"))
        if "category_id" in attrs:
            attrs["category"] = _resolve_category(user, attrs.pop("category_id"))
        product = attrs.get("product", instance.product if instance else None)
        category = attrs.get("category", instance.category if instance else None)
        if product is not None and category is not None:
            raise serializers.ValidationError(
                {"category_id": ["Qoida yo mahsulotga, yo kategoriyaga bo'ladi."]}
            )

        if product is None or not is_fractional(product.unit):
            errors = {
                name: [WHOLE_ERROR]
                for name in ("buy_qty", "bonus_qty", "budget_total")
                if name in attrs and not _whole(attrs[name])
            }
            if errors:
                raise serializers.ValidationError(errors)

        starts = attrs.get("starts_at", instance.starts_at if instance else None)
        ends = attrs.get("ends_at", instance.ends_at if instance else None)
        if starts and ends and starts >= ends:
            raise serializers.ValidationError({"ends_at": ["Tugash vaqti boshlanishidan keyin bo'lsin."]})
        return attrs


class SimulateSerializer(serializers.Serializer):
    product_id = serializers.UUIDField(required=False, allow_null=True)
    quantity = _quantity()

    def validate(self, attrs):
        product = _resolve_product(self.context["request"].user, attrs.get("product_id"))
        if (product is None or not is_fractional(product.unit)) and not _whole(attrs["quantity"]):
            raise serializers.ValidationError({"quantity": [WHOLE_ERROR]})
        attrs["product"] = product
        return attrs


class BreakdownSerializer(serializers.Serializer):
    rule_id = serializers.UUIDField()
    buy_qty = serializers.DecimalField(max_digits=12, decimal_places=3)
    times = serializers.IntegerField()
    bonus_qty = serializers.DecimalField(max_digits=12, decimal_places=3)


class SimulateResultSerializer(serializers.Serializer):
    total_bonus = serializers.DecimalField(max_digits=12, decimal_places=3)
    breakdown = BreakdownSerializer(many=True)


class ReportRowSerializer(serializers.Serializer):
    rule_id = serializers.UUIDField()
    product_id = serializers.UUIDField(allow_null=True)
    product_name = serializers.CharField(allow_null=True)
    category_id = serializers.UUIDField(allow_null=True)
    category_name = serializers.CharField(allow_null=True)
    buy_qty = serializers.DecimalField(max_digits=12, decimal_places=3)
    bonus_qty = serializers.DecimalField(max_digits=12, decimal_places=3)
    is_repeatable = serializers.BooleanField()
    times_used = serializers.IntegerField()
    bonus_given = serializers.DecimalField(max_digits=14, decimal_places=3)
    budget_total = serializers.DecimalField(max_digits=12, decimal_places=3, allow_null=True)
    budget_used = serializers.DecimalField(max_digits=12, decimal_places=3)
    budget_remaining = serializers.DecimalField(max_digits=12, decimal_places=3, allow_null=True)
    is_active = serializers.BooleanField()
    is_archived = serializers.BooleanField()
    status = serializers.CharField()


class TierSerializer(serializers.Serializer):
    buy_qty = _quantity()
    bonus_qty = _quantity()
    is_repeatable = serializers.BooleanField(default=True)


class BulkRulesSerializer(serializers.Serializer):
    """Several tiers for many products (or one category / all products) in one request."""

    target = serializers.ChoiceField(choices=["products", "category", "all"])
    product_ids = serializers.ListField(
        child=serializers.UUIDField(), required=False, max_length=1000, default=list
    )
    category_id = serializers.UUIDField(required=False, allow_null=True)
    tiers = TierSerializer(many=True, min_length=1, max_length=10)
    budget_total = serializers.DecimalField(
        max_digits=12,
        decimal_places=3,
        min_value=QTY_MIN,
        max_value=BUDGET_MAX,
        required=False,
        allow_null=True,
    )
    starts_at = serializers.DateTimeField(required=False, allow_null=True)
    ends_at = serializers.DateTimeField(required=False, allow_null=True)
    is_active = serializers.BooleanField(default=True)
    replace_existing = serializers.BooleanField(default=False)

    def validate(self, attrs):
        user = self.context["request"].user
        tiers = attrs["tiers"]
        buys = [tier["buy_qty"] for tier in tiers]
        if len(set(buys)) != len(buys):
            raise serializers.ValidationError({"tiers": ['Pog\'onalarda "nechta olsa" takrorlanmasin.']})
        if attrs.get("starts_at") and attrs.get("ends_at") and attrs["starts_at"] >= attrs["ends_at"]:
            raise serializers.ValidationError({"ends_at": ["Tugash vaqti boshlanishidan keyin bo'lsin."]})

        target = attrs["target"]
        if target == "products":
            ids = list(dict.fromkeys(attrs["product_ids"]))
            if not ids:
                raise serializers.ValidationError({"product_ids": ["Kamida bitta mahsulot tanlang."]})
            products = list(Product.objects.filter(shop_id=user.shop_id, id__in=ids).order_by("code"))
            if len(products) != len(ids):
                raise NotFound()
            targets = [{"product": product, "category": None} for product in products]
            all_fractional = all(is_fractional(product.unit) for product in products)
        elif target == "category":
            if not attrs.get("category_id"):
                raise serializers.ValidationError({"category_id": ["Kategoriyani tanlang."]})
            targets = [{"product": None, "category": _resolve_category(user, attrs["category_id"])}]
            all_fractional = False
        else:
            targets = [{"product": None, "category": None}]
            all_fractional = False

        if not all_fractional:
            values = [
                *(t["buy_qty"] for t in tiers),
                *(t["bonus_qty"] for t in tiers),
                attrs.get("budget_total"),
            ]
            if not all(_whole(value) for value in values):
                raise serializers.ValidationError({"tiers": [WHOLE_ERROR]})
        attrs["targets"] = targets
        return attrs


class BulkResultSerializer(serializers.Serializer):
    created = serializers.IntegerField()
    replaced = serializers.IntegerField()
    skipped = serializers.ListField(child=serializers.DictField())


class RuleImportResultSerializer(BulkResultSerializer):
    total = serializers.IntegerField()
    errors = serializers.ListField(child=serializers.DictField())
