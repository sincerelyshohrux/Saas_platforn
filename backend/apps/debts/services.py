"""The ONLY place where Customer.balance changes.

Every change writes an append-only DebtEntry in the same transaction while the customer row is locked
(SELECT … FOR UPDATE), so Customer.balance always equals the sum of the customer's entries.
"""

from datetime import timedelta
from decimal import Decimal

from django.db import transaction
from django.db.models import Count, DecimalField, Max, Q, Sum
from django.db.models.functions import Coalesce
from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import NotFound, ValidationError

from apps.audit.services import record
from apps.core.errors import BusinessError
from apps.core.money import q2
from apps.customers.models import Customer
from apps.shops.models import Shop

from .models import KIND_SIGN, PAYMENT_KINDS, DebtEntry, DebtKind

ZERO = Decimal("0.00")


def lock_customer(shop_id, customer_id) -> Customer:
    customer = Customer.objects.select_for_update(no_key=True).filter(shop_id=shop_id, id=customer_id).first()
    if customer is None:
        raise NotFound()
    return customer


def add_debt_entry(
    customer: Customer,
    kind: str,
    amount: Decimal,
    *,
    user=None,
    note: str = "",
    order=None,
    order_return=None,
) -> DebtEntry:
    """Append one signed entry to a customer that the caller has ALREADY locked (see lock_customer).

    `amount` is the absolute value; its sign comes from the kind.
    """
    if not transaction.get_connection().in_atomic_block:
        raise RuntimeError("add_debt_entry must run inside transaction.atomic()")
    value = q2(amount)
    if value <= 0:
        raise ValidationError({"amount": ["Summa 0 dan katta bo'lishi kerak."]})
    signed = value * KIND_SIGN[kind]
    old_balance = customer.balance
    customer.balance = q2(customer.balance + signed)
    fields = ["balance", "updated_at", *_due_date_changes(customer, old_balance)]
    customer.save(update_fields=fields)
    return DebtEntry.objects.create(
        shop_id=customer.shop_id,
        customer=customer,
        kind=kind,
        amount=signed,
        balance_after=customer.balance,
        note=note[:300],
        order=order,
        order_return=order_return,
        created_by=user,
    )


def _due_date_changes(customer: Customer, old_balance: Decimal) -> list[str]:
    """Keep the payment due date in step with the balance (changes `customer`, returns changed fields).

    Settled → debt: due in shop.debt_term_days. Debt → settled (or advance): no due date, no reminders.
    A debt that only grows or shrinks keeps its date, so an overdue customer stays overdue."""
    if customer.balance > 0 and old_balance <= 0 and customer.debt_due_date is None:
        term = Shop.objects.filter(pk=customer.shop_id).values_list("debt_term_days", flat=True).first()
        customer.debt_due_date = timezone.localdate() + timedelta(days=term or 14)
        customer.debt_reminded_on = None
        return ["debt_due_date", "debt_reminded_on"]
    if customer.balance <= 0 and (
        customer.debt_due_date is not None or customer.debt_reminded_on is not None
    ):
        customer.debt_due_date = None
        customer.debt_reminded_on = None
        return ["debt_due_date", "debt_reminded_on"]
    return []


MANUAL_KINDS = {
    "debt": DebtKind.MANUAL_DEBT,
    "payment": DebtKind.MANUAL_PAYMENT,
    "refund": DebtKind.REFUND,
}


@transaction.atomic
def record_manual_entry(user, customer_id, entry_type: str, amount: Decimal, note: str = "", request=None):
    """Shop admin writes a debt, takes a payment or refunds cash from an advance.

    - a payment larger than the debt is allowed: the rest becomes an advance (negative balance);
    - a refund is allowed only from an existing advance: amount ≤ −balance.
    """
    customer = lock_customer(user.shop_id, customer_id)
    kind = MANUAL_KINDS[entry_type]
    if kind == DebtKind.REFUND:
        advance = -customer.balance if customer.balance < 0 else ZERO
        if advance <= 0:
            raise BusinessError(
                "refund_without_advance",
                "Mijozda avans yo'q: qaytariladigan pul mavjud emas.",
                fields={"amount": ["Mijozda avans yo'q."]},
            )
        if q2(amount) > advance:
            raise BusinessError(
                "refund_exceeds_advance",
                "Qaytariladigan summa avansdan oshmasligi kerak.",
                fields={"amount": [f"Ko'pi bilan {advance:f} so'm qaytarish mumkin."]},
                status_code=status.HTTP_400_BAD_REQUEST,
            )
    old_balance = customer.balance
    entry = add_debt_entry(customer, kind, amount, user=user, note=note)
    record(
        "debt.entry_created",
        user=user,
        obj=customer,
        old={"balance": old_balance},
        new={"balance": customer.balance, "kind": kind, "amount": entry.amount, "note": note},
        request=request,
    )
    return customer, entry


def debtor_queryset(shop_id):
    """Customers annotated with the date of their last payment."""
    return Customer.objects.filter(shop_id=shop_id).annotate(
        last_payment_at=Max("debt_entries__created_at", filter=Q(debt_entries__kind__in=PAYMENT_KINDS))
    )


def debt_stats(shop_id) -> dict:
    decimal = DecimalField(max_digits=20, decimal_places=2)
    customers = Customer.objects.filter(shop_id=shop_id)
    overdue = Q(balance__gt=0, debt_due_date__lt=timezone.localdate())
    totals = customers.aggregate(
        total_debt=Coalesce(Sum("balance", filter=Q(balance__gt=0)), ZERO, output_field=decimal),
        total_advance=Coalesce(Sum("balance", filter=Q(balance__lt=0)), ZERO, output_field=decimal),
        overdue_debt=Coalesce(Sum("balance", filter=overdue), ZERO, output_field=decimal),
        debtors_count=Count("id", filter=Q(balance__gt=0)),
        advances_count=Count("id", filter=Q(balance__lt=0)),
        overdue_count=Count("id", filter=overdue),
    )
    return {
        "total_debt": totals["total_debt"],
        "debtors_count": totals["debtors_count"],
        "total_advance": -totals["total_advance"],
        "advances_count": totals["advances_count"],
        "overdue_debt": totals["overdue_debt"],
        "overdue_count": totals["overdue_count"],
    }


def customer_debt_summary(customer: Customer) -> dict:
    decimal = DecimalField(max_digits=20, decimal_places=2)
    entries = DebtEntry.objects.filter(shop_id=customer.shop_id, customer=customer)
    totals = entries.aggregate(
        debited=Coalesce(Sum("amount", filter=Q(amount__gt=0)), ZERO, output_field=decimal),
        paid=Coalesce(Sum("amount", filter=Q(kind__in=PAYMENT_KINDS)), ZERO, output_field=decimal),
        last_payment_at=Max("created_at", filter=Q(kind__in=PAYMENT_KINDS)),
    )
    return {
        "total_debited": totals["debited"],
        "total_paid": -totals["paid"],
        "last_payment_at": totals["last_payment_at"],
    }
