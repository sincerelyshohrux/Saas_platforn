"""Server → dashboard pushes over Channels groups (one group per shop, shop admins only)."""

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer


def shop_group(shop_id) -> str:
    # Group names allow only ASCII letters, digits, hyphens, underscores and periods.
    return f"shop_{shop_id.hex if hasattr(shop_id, 'hex') else str(shop_id).replace('-', '')}"


def _send(shop_id, message: dict) -> None:
    layer = get_channel_layer()
    if layer is None:
        return
    async_to_sync(layer.group_send)(shop_group(shop_id), message)


def publish_order_new(order_id) -> None:
    from apps.orders.models import Order

    order = Order.objects.select_related("customer", "created_by").filter(pk=order_id).first()
    if order is None:
        return
    _send(
        order.shop_id,
        {
            "type": "order.new",
            "order": {
                "id": str(order.id),
                "number": order.number,
                "customer_name": order.customer.name,
                "total": str(order.total),
                "source": order.source,
                "created_by_name": order.created_by.full_name or order.created_by.username,
                "latitude": None if order.latitude is None else str(order.latitude),
                "longitude": None if order.longitude is None else str(order.longitude),
                "created_at": order.created_at.isoformat(),
            },
        },
    )
