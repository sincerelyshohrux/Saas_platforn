from django.db import transaction

from apps.audit.services import record

from .models import Customer

AUDITED_FIELDS = (
    "name",
    "phone",
    "address",
    "region",
    "latitude",
    "longitude",
    "telegram_username",
    "note",
    "is_active",
    "credit_limit",
    "debt_due_date",
)

ADMIN_ONLY_FIELDS = ("note", "is_active", "credit_limit", "debt_due_date")


def _snapshot(customer: Customer) -> dict:
    return {field: getattr(customer, field) for field in AUDITED_FIELDS}


@transaction.atomic
def create_customer(user, data: dict, request=None) -> Customer:
    customer = Customer.objects.create(shop_id=user.shop_id, created_by=user, **data)
    record("customer.created", user=user, obj=customer, new=_snapshot(customer), request=request)
    return customer


@transaction.atomic
def update_customer(customer: Customer, data: dict, user, request=None) -> Customer:
    # Lock to serialise with balance changes; `balance` is never written here.
    customer = Customer.objects.select_for_update(no_key=True).get(pk=customer.pk, shop_id=user.shop_id)
    old = _snapshot(customer)
    fields = list(data.keys())
    if "debt_due_date" in data and data["debt_due_date"] != customer.debt_due_date:
        customer.debt_reminded_on = None  # a moved date may need a fresh reminder today
        fields.append("debt_reminded_on")
    for field, value in data.items():
        setattr(customer, field, value)
    customer.save(update_fields=[*fields, "updated_at"])
    new = _snapshot(customer)
    changed = {k: v for k, v in old.items() if new[k] != v}
    if changed:
        record(
            "customer.updated",
            user=user,
            obj=customer,
            old=changed,
            new={k: new[k] for k in changed},
            request=request,
        )
    return customer
