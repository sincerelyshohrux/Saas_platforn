from rest_framework import serializers

from apps.catalog.images import image_url
from apps.catalog.models import Category, Product
from apps.orders.models import Order, OrderItem
from apps.orders.serializers import ItemInputSerializer

from .models import TelegramChat


class LinkSerializer(serializers.Serializer):
    url = serializers.URLField()
    expires_at = serializers.DateTimeField()


class InviteSerializer(LinkSerializer):
    qr_svg = serializers.CharField(help_text="QR code of `url` as an SVG document")


class TelegramStatusSerializer(serializers.Serializer):
    linked = serializers.BooleanField()
    configured = serializers.BooleanField()
    bot_username = serializers.CharField(allow_blank=True)
    bot_enabled = serializers.BooleanField(help_text="Platform switch (super admin)")
    shop_enabled = serializers.BooleanField(help_text="This shop's switch (shop admin)")


class SwitchSerializer(serializers.Serializer):
    enabled = serializers.BooleanField()


class AdminBotSerializer(serializers.Serializer):
    enabled = serializers.BooleanField()
    configured = serializers.BooleanField()
    bot_username = serializers.CharField(allow_blank=True)
    paused_shops = serializers.IntegerField(help_text="Shops that switched their own bot off")


# ---------------------------------------------------------------------------------------------- Mini App


class TmaAuthSerializer(serializers.Serializer):
    init_data = serializers.CharField(max_length=4096, trim_whitespace=False)
    shop = serializers.CharField(max_length=40)


class TmaRefreshSerializer(serializers.Serializer):
    refresh = serializers.CharField(max_length=2048)


class TmaShopSerializer(serializers.Serializer):
    name = serializers.CharField()
    slug = serializers.CharField()
    phone = serializers.CharField(allow_blank=True)


class TmaCustomerSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField()
    phone = serializers.CharField(allow_blank=True)
    address = serializers.CharField(allow_blank=True)
    balance = serializers.DecimalField(max_digits=14, decimal_places=2)
    latitude = serializers.DecimalField(max_digits=9, decimal_places=6, allow_null=True)
    longitude = serializers.DecimalField(max_digits=9, decimal_places=6, allow_null=True)


class TmaSessionSerializer(serializers.Serializer):
    access = serializers.CharField()
    refresh = serializers.CharField()
    shop = TmaShopSerializer()
    customer = TmaCustomerSerializer()
    language = serializers.ChoiceField(
        choices=TelegramChat.Language.choices,
        allow_null=True,
        help_text="Language picked in the bot (/lang); null = follow the Telegram app.",
    )


class TmaMeSerializer(serializers.Serializer):
    shop = TmaShopSerializer()
    customer = TmaCustomerSerializer()


class TmaTokensSerializer(serializers.Serializer):
    access = serializers.CharField()
    refresh = serializers.CharField()


class TmaCategorySerializer(serializers.ModelSerializer):
    class Meta:
        model = Category
        fields = ["id", "name"]
        read_only_fields = fields


class TmaProductSerializer(serializers.ModelSerializer):
    """Customer-facing product: no cost price, no exact stock (only whether it is available)."""

    in_stock = serializers.SerializerMethodField()
    image_url = serializers.SerializerMethodField()
    thumbnail_url = serializers.SerializerMethodField()
    category_id = serializers.UUIDField(read_only=True, allow_null=True)

    class Meta:
        model = Product
        fields = [
            "id",
            "code",
            "name",
            "price",
            "unit",
            "in_stock",
            "image_url",
            "thumbnail_url",
            "category_id",
        ]
        read_only_fields = fields

    def get_in_stock(self, product: Product) -> bool:
        return product.stock > 0

    def get_image_url(self, product: Product) -> str | None:
        return image_url(product.image, self.context.get("request"))

    def get_thumbnail_url(self, product: Product) -> str | None:
        return image_url(product.thumbnail, self.context.get("request"))


class TmaPreviewInputSerializer(serializers.Serializer):
    items = ItemInputSerializer(many=True, min_length=1, max_length=200)


class TmaPreviewLineSerializer(serializers.Serializer):
    """Like the staff preview line, but the customer never sees the exact stock: only whether it is short."""

    product_id = serializers.UUIDField()
    code = serializers.CharField()
    name = serializers.CharField()
    unit = serializers.CharField()
    quantity = serializers.DecimalField(max_digits=12, decimal_places=3)
    unit_price = serializers.DecimalField(max_digits=14, decimal_places=2)
    line_total = serializers.DecimalField(max_digits=14, decimal_places=2)
    bonus_qty = serializers.DecimalField(max_digits=12, decimal_places=3)
    short = serializers.SerializerMethodField()

    def get_short(self, line) -> bool:
        return line["shortage"] > 0


class TmaPreviewSerializer(serializers.Serializer):
    lines = TmaPreviewLineSerializer(many=True)
    total = serializers.DecimalField(max_digits=14, decimal_places=2)
    customer_balance = serializers.DecimalField(max_digits=14, decimal_places=2, allow_null=True)


class TmaOrderCreateSerializer(serializers.Serializer):
    items = ItemInputSerializer(many=True, min_length=1, max_length=200)
    latitude = serializers.DecimalField(max_digits=9, decimal_places=6, min_value=-90, max_value=90)
    longitude = serializers.DecimalField(max_digits=9, decimal_places=6, min_value=-180, max_value=180)
    accuracy = serializers.IntegerField(min_value=0, max_value=100_000, required=False, allow_null=True)
    address = serializers.CharField(max_length=300, required=False, allow_blank=True)
    comment = serializers.CharField(max_length=500, required=False, allow_blank=True)


class TmaOrderItemSerializer(serializers.ModelSerializer):
    class Meta:
        model = OrderItem
        fields = [
            "product_name",
            "unit",
            "quantity",
            "unit_price",
            "line_total",
            "is_bonus",
            "returned_quantity",
        ]
        read_only_fields = fields


class TmaOrderSerializer(serializers.ModelSerializer):
    items_count = serializers.SerializerMethodField()

    class Meta:
        model = Order
        fields = [
            "id",
            "number",
            "status",
            "source",
            "total",
            "paid_amount",
            "debt_amount",
            "address",
            "comment",
            "created_at",
            "delivered_at",
            "items_count",
        ]
        read_only_fields = fields

    def get_items_count(self, order: Order) -> int:
        return sum(1 for item in order.items.all() if not item.is_bonus)


class TmaOrderDetailSerializer(TmaOrderSerializer):
    items = TmaOrderItemSerializer(many=True, read_only=True)

    class Meta(TmaOrderSerializer.Meta):
        fields = [*TmaOrderSerializer.Meta.fields, "items", "latitude", "longitude"]
        read_only_fields = fields
