from django.conf import settings
from django.db import models
from django.db.models import Q

from apps.core.ids import uuid7
from apps.core.models import TenantModel


class VehicleKind(models.TextChoices):
    CAR = "car", "Yengil"
    VAN = "van", "Furgon"
    TRUCK = "truck", "Yuk mashinasi"
    TRAILER = "trailer", "Tirkama"
    MOTORCYCLE = "motorcycle", "Mototsikl"


class Vehicle(TenantModel):
    """No photo: plate number + name identify it. Deactivated instead of deleted."""

    plate_number = models.CharField(max_length=12)  # normalized, no spaces: "01A123BC" / "01123ABC"
    name = models.CharField(max_length=100)
    kind = models.CharField(max_length=12, choices=VehicleKind.choices, default=VehicleKind.VAN)
    capacity_kg = models.DecimalField(max_digits=10, decimal_places=1, null=True, blank=True)
    default_driver = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, related_name="+"
    )
    note = models.CharField(max_length=300, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["name", "plate_number"]
        constraints = [
            models.UniqueConstraint(
                fields=["shop", "plate_number"],
                condition=Q(is_active=True),
                name="vehicle_shop_plate_active_uniq",
            ),
            models.CheckConstraint(
                condition=Q(capacity_kg__isnull=True) | Q(capacity_kg__gt=0), name="vehicle_capacity_positive"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.name} {self.plate_number}"


class TripStatus(models.TextChoices):
    PLANNED = "planned", "Rejalashtirilgan"
    IN_PROGRESS = "in_progress", "Yo'lda"
    COMPLETED = "completed", "Yakunlangan"
    CANCELLED = "cancelled", "Bekor qilingan"


class TripCounter(models.Model):
    shop = models.OneToOneField("shops.Shop", on_delete=models.CASCADE, primary_key=True, related_name="+")
    last_number = models.PositiveIntegerField(default=0)

    def __str__(self) -> str:
        return f"{self.shop_id}: {self.last_number}"


class DeliveryTrip(TenantModel):
    number = models.PositiveIntegerField()
    date = models.DateField()  # Tashkent day
    # No vehicle = an agent or the shop admin delivers with their own transport.
    vehicle = models.ForeignKey(
        Vehicle, on_delete=models.PROTECT, related_name="trips", null=True, blank=True
    )
    # The courier: a driver, an agent or the shop admin themself.
    driver = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="delivery_trips"
    )
    status = models.CharField(max_length=12, choices=TripStatus.choices, default=TripStatus.PLANNED)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)
    planned_weight_kg = models.DecimalField(max_digits=12, decimal_places=3, default=0)
    note = models.CharField(max_length=300, blank=True)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")

    class Meta:
        ordering = ["-date", "-number"]
        constraints = [models.UniqueConstraint(fields=["shop", "number"], name="trip_shop_number_uniq")]
        indexes = [
            models.Index(fields=["shop", "date", "status"], name="trip_shop_date_status_idx"),
            models.Index(fields=["driver", "date"], name="trip_driver_date_idx"),
        ]

    def __str__(self) -> str:
        return f"Reys #{self.number}"


class StopStatus(models.TextChoices):
    PENDING = "pending", "Kutilmoqda"
    ARRIVED = "arrived", "Yetib keldi"
    DELIVERED = "delivered", "Topshirildi"
    FAILED = "failed", "Topshirilmadi"
    SKIPPED = "skipped", "O'tkazib yuborildi"


class FailureReason(models.TextChoices):
    ABSENT = "absent", "Mijoz yo'q"
    REFUSED = "refused", "Rad etdi"
    CLOSED = "closed", "Yopiq"
    WRONG_ADDRESS = "wrong_address", "Manzil noto'g'ri"
    OTHER = "other", "Boshqa"


class DeliveryStop(TenantModel):
    """One order on one trip. `is_active` = the order is held by this stop (one active stop per order)."""

    trip = models.ForeignKey(DeliveryTrip, on_delete=models.CASCADE, related_name="stops")
    order = models.ForeignKey("orders.Order", on_delete=models.PROTECT, related_name="delivery_stops")
    customer = models.ForeignKey("customers.Customer", on_delete=models.PROTECT, related_name="+")
    sequence = models.PositiveSmallIntegerField()
    status = models.CharField(max_length=10, choices=StopStatus.choices, default=StopStatus.PENDING)
    is_active = models.BooleanField(default=True)
    failure_reason = models.CharField(max_length=16, choices=FailureReason.choices, blank=True)
    note = models.CharField(max_length=300, blank=True)
    weight_kg = models.DecimalField(max_digits=12, decimal_places=3, default=0)
    arrived_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    collected_amount = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    # Snapshot of the customer's pin at planning time and the point where "Delivered" was pressed.
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    delivered_latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    delivered_longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    delivered_accuracy = models.PositiveIntegerField(null=True, blank=True)

    class Meta:
        ordering = ["trip", "sequence"]
        constraints = [
            models.UniqueConstraint(
                fields=["order"], condition=Q(is_active=True), name="stop_one_active_per_order"
            ),
            models.CheckConstraint(condition=Q(collected_amount__gte=0), name="stop_collected_non_negative"),
        ]
        indexes = [models.Index(fields=["trip", "sequence"], name="stop_trip_seq_idx")]

    def __str__(self) -> str:
        return f"{self.trip_id} #{self.sequence}"


class CashHandover(models.Model):
    """End-of-trip cash reconciliation: what the driver collected vs what the admin received."""

    id = models.UUIDField(primary_key=True, default=uuid7, editable=False)
    shop = models.ForeignKey("shops.Shop", on_delete=models.PROTECT, related_name="+")
    trip = models.OneToOneField(DeliveryTrip, on_delete=models.PROTECT, related_name="cash_handover")
    driver = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    expected_amount = models.DecimalField(max_digits=14, decimal_places=2)
    handed_amount = models.DecimalField(max_digits=14, decimal_places=2)
    difference = models.DecimalField(max_digits=14, decimal_places=2)
    note = models.CharField(max_length=300, blank=True)
    received_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(handed_amount__gte=0), name="cash_handed_non_negative")
        ]

    def __str__(self) -> str:
        return f"{self.trip_id}: {self.handed_amount}"
