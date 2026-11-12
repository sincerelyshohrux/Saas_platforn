"""Subscription payment requests (invoices).

A shop admin picks a period, gets an invoice with a unique reference (e.g. KRV-4F7Q2A) and the
platform's payment details, pays by card transfer / bank / any app, uploads the receipt, and the
platform owner approves it. Approval extends the subscription through the normal service.

`provider` keeps the door open for online providers (Click, Payme, Uzum, Octo...): an adapter would
create the same request, redirect to the provider and approve it from the provider's callback.
"""

from django.conf import settings
from django.db import models
from django.db.models import Q

from apps.core.models import TimeStampedModel
from apps.shops.models import Shop, SubscriptionPayment


class PaymentProvider(models.TextChoices):
    MANUAL = "manual", "Karta / bank o'tkazmasi"


class RequestStatus(models.TextChoices):
    PENDING = "pending", "To'lov kutilmoqda"
    SUBMITTED = "submitted", "Chek yuborildi"
    APPROVED = "approved", "Tasdiqlandi"
    REJECTED = "rejected", "Rad etildi"
    CANCELLED = "cancelled", "Bekor qilindi"


OPEN_STATUSES = (RequestStatus.PENDING, RequestStatus.SUBMITTED)


class PaymentRequest(TimeStampedModel):
    shop = models.ForeignKey(Shop, on_delete=models.PROTECT, related_name="payment_requests")
    reference = models.CharField(max_length=16, unique=True)
    period = models.CharField(max_length=4)  # 1m | 3m | 6m | 1y
    # Price snapshot at creation: later price changes never change an issued invoice.
    amount = models.DecimalField(max_digits=14, decimal_places=2)
    list_amount = models.DecimalField(max_digits=14, decimal_places=2)
    discount_percent = models.DecimalField(max_digits=5, decimal_places=2)
    provider = models.CharField(
        max_length=16, choices=PaymentProvider.choices, default=PaymentProvider.MANUAL
    )
    status = models.CharField(max_length=16, choices=RequestStatus.choices, default=RequestStatus.PENDING)
    receipt = models.CharField(max_length=255, blank=True)  # private storage path, served only via the API
    receipt_type = models.CharField(max_length=40, blank=True)
    payer_note = models.CharField(max_length=300, blank=True)
    submitted_at = models.DateTimeField(null=True, blank=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name="+"
    )
    reject_reason = models.CharField(max_length=300, blank=True)
    payment = models.OneToOneField(
        SubscriptionPayment, on_delete=models.PROTECT, null=True, blank=True, related_name="request"
    )
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["status", "submitted_at"], name="payreq_status_idx")]
        constraints = [
            # At most one open invoice per shop: no double payments for the same period.
            models.UniqueConstraint(
                fields=["shop"], condition=Q(status__in=OPEN_STATUSES), name="payreq_one_open_per_shop"
            ),
            models.CheckConstraint(condition=Q(amount__gt=0), name="payreq_amount_positive"),
        ]

    def __str__(self) -> str:
        return f"{self.reference} {self.status}"
