"""Side effects of a committed order: dashboard push (WebSocket), the shop admins' Telegram message and
the receipt to the customer's Telegram (when the customer is linked).

Runs from `transaction.on_commit`, so a failure here can never roll back or fail the order itself.
"""

import logging

logger = logging.getLogger(__name__)


def order_created(order_id) -> None:
    from apps.realtime.publish import publish_order_new
    from apps.telegram_bot.tasks import notify_new_order, send_order_receipt

    try:
        publish_order_new(order_id)
    except Exception:  # noqa: BLE001 - Redis down must not break order creation
        logger.exception("realtime publish failed for order %s", order_id)
    try:
        notify_new_order.delay(str(order_id))
    except Exception:  # noqa: BLE001 - broker down must not break order creation
        logger.exception("telegram notification could not be queued for order %s", order_id)
    try:
        send_order_receipt.delay(str(order_id))
    except Exception:  # noqa: BLE001 - broker down must not break order creation
        logger.exception("telegram receipt could not be queued for order %s", order_id)
