import secrets
from functools import partial

from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.accounts.models import User
from apps.audit.services import record
from apps.core.errors import BusinessError
from apps.core.roles import Role
from apps.shops import pricing
from apps.shops.models import PaymentMethod, PlatformPricing, Shop
from apps.shops.services import extend_subscription, shop_admin_of

from .models import OPEN_STATUSES, PaymentRequest, RequestStatus
from .receipts import delete_receipt, store_receipt

# No 0/O/1/I: references are read aloud and typed into bank apps.
ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"

MSG_DISABLED = "Onlayn to'lov hozircha yoqilmagan. Administratorga murojaat qiling."
MSG_UNDER_REVIEW = "Oldingi to'lov tekshirilmoqda. Tasdiqlangandan keyin yangisini yarating."
MSG_CANCEL_ONLY_PENDING = "Faqat to'lanmagan hisobni bekor qilish mumkin."
MSG_APPROVE_ONLY_SUBMITTED = "Faqat chek yuborilgan to'lovni tasdiqlash mumkin."
MSG_REJECT_ONLY_SUBMITTED = "Faqat chek yuborilgan to'lovni rad etish mumkin."


def new_reference() -> str:
    return "KRV-" + "".join(secrets.choice(ALPHABET) for _ in range(6))


def payments_enabled() -> bool:
    current = PlatformPricing.current()
    return current.monthly_price > 0 and bool(current.pay_card_number or current.pay_details.strip())


def open_request(shop: Shop) -> PaymentRequest | None:
    return PaymentRequest.objects.filter(shop=shop, status__in=OPEN_STATUSES).first()


@transaction.atomic
def create_request(shop: Shop, period: str, actor: User, request=None) -> PaymentRequest:
    """Issue an invoice. An unpaid (pending) invoice is replaced; one with a receipt under review is not."""
    if period not in pricing.MONTHS:
        raise BusinessError("invalid_period", "Muddatni tanlang.", fields={"period": ["Muddatni tanlang."]})
    if not payments_enabled():
        raise BusinessError(
            "payments_disabled", "Onlayn to'lov hozircha yoqilmagan. Administratorga murojaat qiling."
        )
    shop = Shop.objects.select_for_update(no_key=True).get(pk=shop.pk)  # serialize invoices per shop
    if shop.plan_expires_at is None:
        raise BusinessError("subscription_unlimited", "Obunangiz cheksiz: to'lov kerak emas.")
    current = open_request(shop)
    if current and current.status == RequestStatus.SUBMITTED:
        raise BusinessError(
            "payment_under_review",
            "Oldingi to'lov tekshirilmoqda. Tasdiqlangandan keyin yangisini yarating.",
            status_code=409,
        )
    if current:
        current.status = RequestStatus.CANCELLED
        current.save(update_fields=["status", "updated_at"])
    settings_row = PlatformPricing.current()
    offer = pricing.quote(settings_row.monthly_price, period, pricing.discount_for(settings_row, period))
    for _ in range(5):
        try:
            with transaction.atomic():
                created = PaymentRequest.objects.create(
                    shop=shop,
                    reference=new_reference(),
                    period=period,
                    amount=offer.price,
                    list_amount=offer.list_price,
                    discount_percent=offer.discount_percent,
                    created_by=actor,
                )
            break
        except IntegrityError:  # reference collision (32^6 ≈ 1e9): just draw again
            continue
    else:  # pragma: no cover
        raise BusinessError("try_again", "Qayta urinib ko'ring.")
    record(
        "billing.request_created",
        user=actor,
        shop=shop,
        obj=created,
        new={"reference": created.reference, "period": period, "amount": offer.price},
        request=request,
    )
    return created


def _lock(pk, **filters) -> PaymentRequest:
    found = PaymentRequest.objects.select_for_update().filter(pk=pk, **filters).first()
    if found is None:
        raise BusinessError("not_found", "To'lov topilmadi.", status_code=404)
    return found


@transaction.atomic
def submit_receipt(shop: Shop, pk, upload, note: str, actor: User, request=None) -> PaymentRequest:
    item = _lock(pk, shop=shop)
    if item.status not in OPEN_STATUSES:
        raise BusinessError("payment_closed", "Bu to'lov yopilgan. Yangi to'lov yarating.", status_code=409)
    old = item.receipt
    item.receipt, item.receipt_type = store_receipt(shop.id, upload)
    item.payer_note = note
    item.status = RequestStatus.SUBMITTED
    item.submitted_at = timezone.now()
    item.save(update_fields=["receipt", "receipt_type", "payer_note", "status", "submitted_at", "updated_at"])
    transaction.on_commit(partial(delete_receipt, old))
    record(
        "billing.receipt_submitted",
        user=actor,
        shop=shop,
        obj=item,
        new={"reference": item.reference},
        request=request,
    )
    _notify_owners(item)
    return item


def _notify_owners(item: PaymentRequest) -> None:
    """Tell every platform owner with a linked Telegram that a receipt is waiting for review."""
    from apps.telegram_bot import switch
    from apps.telegram_bot.language import chat_language
    from apps.telegram_bot.tasks import send_message
    from apps.telegram_bot.texts import money, text

    if not switch.bot_enabled():
        return
    owners = User.objects.filter(
        role=Role.SUPER_ADMIN, is_active=True, telegram_chat_id__isnull=False
    ).values_list("telegram_chat_id", "language")
    for chat_id, language in owners:
        body = text(
            chat_language(chat_id) or language,
            "pay_submitted_owner",
            shop=item.shop.name,
            months=pricing.MONTHS[item.period],
            amount=money(item.amount),
            ref=item.reference,
        )
        transaction.on_commit(partial(send_message.delay, chat_id, body))


@transaction.atomic
def cancel_request(shop: Shop, pk, actor: User, request=None) -> PaymentRequest:
    item = _lock(pk, shop=shop)
    if item.status != RequestStatus.PENDING:
        raise BusinessError(
            "payment_closed", "Faqat to'lanmagan hisobni bekor qilish mumkin.", status_code=409
        )
    item.status = RequestStatus.CANCELLED
    item.save(update_fields=["status", "updated_at"])
    record("billing.request_cancelled", user=actor, shop=shop, obj=item, request=request)
    return item


def _notify(item: PaymentRequest, key: str, **values) -> None:
    admin = shop_admin_of(item.shop)
    if not admin.telegram_chat_id:
        return
    from apps.telegram_bot.language import chat_language
    from apps.telegram_bot.tasks import send_message
    from apps.telegram_bot.texts import text

    lang = chat_language(admin.telegram_chat_id) or admin.language
    body = text(lang, key, ref=item.reference, shop=item.shop.name, **values)
    transaction.on_commit(lambda: send_message.delay(admin.telegram_chat_id, body))


@transaction.atomic
def approve(pk, actor: User, request=None) -> PaymentRequest:
    """The money arrived: extend by the invoiced period for the invoiced amount (idempotent per request)."""
    item = _lock(pk)
    if item.status != RequestStatus.SUBMITTED:
        raise BusinessError(
            "payment_not_submitted", "Faqat chek yuborilgan to'lovni tasdiqlash mumkin.", status_code=409
        )
    shop = extend_subscription(
        item.shop,
        period=item.period,
        amount=item.amount,
        actor=actor,
        method=PaymentMethod.TRANSFER,
        note=item.reference,
        request=request,
    )
    item.payment = shop.subscription_payments.order_by("-created_at").first()
    item.status = RequestStatus.APPROVED
    item.reviewed_by, item.reviewed_at = actor, timezone.now()
    item.save(update_fields=["payment", "status", "reviewed_by", "reviewed_at", "updated_at"])
    record(
        "billing.request_approved",
        user=actor,
        shop=item.shop,
        obj=item,
        new={"reference": item.reference, "amount": item.amount},
        request=request,
    )
    end = shop.plan_expires_at
    _notify(item, "pay_approved", date=timezone.localtime(end).strftime("%d.%m.%Y") if end else "∞")
    return item


@transaction.atomic
def reject(pk, reason: str, actor: User, request=None) -> PaymentRequest:
    item = _lock(pk)
    if item.status != RequestStatus.SUBMITTED:
        raise BusinessError(
            "payment_not_submitted", "Faqat chek yuborilgan to'lovni rad etish mumkin.", status_code=409
        )
    item.status = RequestStatus.REJECTED
    item.reject_reason = reason
    item.reviewed_by, item.reviewed_at = actor, timezone.now()
    item.save(update_fields=["status", "reject_reason", "reviewed_by", "reviewed_at", "updated_at"])
    record(
        "billing.request_rejected",
        user=actor,
        shop=item.shop,
        obj=item,
        new={"reference": item.reference, "reason": reason},
        request=request,
    )
    _notify(item, "pay_rejected", reason=reason)
    return item
