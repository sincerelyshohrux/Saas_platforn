from decimal import Decimal

from rest_framework import serializers

from .models import CashHandover, DeliveryStop, DeliveryTrip, FailureReason, Vehicle, VehicleKind
from .plates import format_plate


def _money():
    return serializers.DecimalField(max_digits=16, decimal_places=2)


def _kg():
    return serializers.DecimalField(max_digits=14, decimal_places=3)


class PersonSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField()
    role = serializers.CharField()


def person(user) -> dict | None:
    return {"id": user.id, "name": user.full_name or user.username, "role": user.role} if user else None


class VehicleSerializer(serializers.ModelSerializer):
    plate_display = serializers.SerializerMethodField()
    default_driver = serializers.SerializerMethodField()

    class Meta:
        model = Vehicle
        fields = [
            "id",
            "plate_number",
            "plate_display",
            "name",
            "kind",
            "capacity_kg",
            "default_driver",
            "note",
            "is_active",
            "created_at",
        ]
        read_only_fields = fields

    def get_plate_display(self, vehicle: Vehicle) -> str:
        return format_plate(vehicle.plate_number)

    def get_default_driver(self, vehicle: Vehicle) -> dict | None:
        return person(vehicle.default_driver)


class VehicleWriteSerializer(serializers.Serializer):
    plate_number = serializers.CharField(max_length=20)
    name = serializers.CharField(max_length=100)
    kind = serializers.ChoiceField(choices=VehicleKind.choices, required=False)
    capacity_kg = serializers.DecimalField(
        max_digits=10, decimal_places=1, min_value=Decimal("0.1"), required=False, allow_null=True
    )
    default_driver_id = serializers.UUIDField(required=False, allow_null=True)
    note = serializers.CharField(max_length=300, required=False, allow_blank=True)
    is_active = serializers.BooleanField(required=False)

    def validate_name(self, value: str) -> str:
        value = " ".join(value.split())
        if len(value) < 2:
            raise serializers.ValidationError("Kamida 2 belgi.")
        return value


class QueueOrderSerializer(serializers.Serializer):
    order_id = serializers.UUIDField()
    number = serializers.IntegerField()
    customer_id = serializers.UUIDField()
    customer_name = serializers.CharField()
    phone = serializers.CharField()
    address = serializers.CharField()
    region = serializers.CharField()
    latitude = serializers.DecimalField(max_digits=9, decimal_places=6, allow_null=True)
    longitude = serializers.DecimalField(max_digits=9, decimal_places=6, allow_null=True)
    has_location = serializers.BooleanField()
    total = _money()
    debt_amount = _money()
    weight_kg = _kg()
    created_at = serializers.DateTimeField()


class StopSerializer(serializers.ModelSerializer):
    """Admin view of a stop."""

    order_number = serializers.IntegerField(source="order.number", read_only=True)
    order_total = serializers.DecimalField(
        source="order.total", max_digits=14, decimal_places=2, read_only=True
    )
    amount_to_collect = serializers.DecimalField(
        source="order.debt_amount", max_digits=14, decimal_places=2, read_only=True
    )
    customer_name = serializers.CharField(source="customer.name", read_only=True)
    customer_phone = serializers.CharField(source="customer.phone", read_only=True)
    address = serializers.CharField(source="customer.address", read_only=True)

    class Meta:
        model = DeliveryStop
        fields = [
            "id",
            "sequence",
            "status",
            "is_active",
            "order_id",
            "order_number",
            "order_total",
            "amount_to_collect",
            "customer_id",
            "customer_name",
            "customer_phone",
            "address",
            "latitude",
            "longitude",
            "weight_kg",
            "collected_amount",
            "failure_reason",
            "note",
            "arrived_at",
            "completed_at",
            "delivered_latitude",
            "delivered_longitude",
        ]
        read_only_fields = fields


class TripSerializer(serializers.ModelSerializer):
    vehicle = VehicleSerializer(read_only=True, allow_null=True)
    driver = serializers.SerializerMethodField()
    stops_total = serializers.IntegerField(read_only=True, default=0)
    stops_delivered = serializers.IntegerField(read_only=True, default=0)
    stops_failed = serializers.IntegerField(read_only=True, default=0)
    delivered_kg = serializers.DecimalField(max_digits=14, decimal_places=3, read_only=True, default=0)
    collected = serializers.DecimalField(max_digits=16, decimal_places=2, read_only=True, default=0)
    cash_handed = serializers.SerializerMethodField()

    class Meta:
        model = DeliveryTrip
        fields = [
            "id",
            "number",
            "date",
            "status",
            "vehicle",
            "driver",
            "planned_weight_kg",
            "note",
            "started_at",
            "finished_at",
            "stops_total",
            "stops_delivered",
            "stops_failed",
            "delivered_kg",
            "collected",
            "cash_handed",
            "created_at",
        ]
        read_only_fields = fields

    def get_driver(self, trip: DeliveryTrip) -> dict | None:
        return person(trip.driver)

    def get_cash_handed(self, trip: DeliveryTrip) -> dict | None:
        handover = getattr(trip, "cash_handover", None)
        if handover is None:
            return None
        return {
            "expected_amount": f"{handover.expected_amount:.2f}",
            "handed_amount": f"{handover.handed_amount:.2f}",
            "difference": f"{handover.difference:.2f}",
            "created_at": handover.created_at.isoformat(),
        }


class TripDetailSerializer(TripSerializer):
    stops = serializers.SerializerMethodField()

    class Meta(TripSerializer.Meta):
        fields = [*TripSerializer.Meta.fields, "stops"]
        read_only_fields = fields

    def get_stops(self, trip: DeliveryTrip) -> list[dict]:
        stops = trip.stops.exclude(status="skipped").select_related("order", "customer").order_by("sequence")
        return StopSerializer(stops, many=True).data


class TripWriteSerializer(serializers.Serializer):
    date = serializers.DateField()
    vehicle_id = serializers.UUIDField(required=False, allow_null=True, help_text="Empty = own transport")
    driver_id = serializers.UUIDField(help_text="Courier: a driver, an agent or the shop admin")
    order_ids = serializers.ListField(child=serializers.UUIDField(), min_length=1, max_length=150)
    note = serializers.CharField(max_length=300, required=False, allow_blank=True)


class TripUpdateSerializer(serializers.Serializer):
    date = serializers.DateField(required=False)
    vehicle_id = serializers.UUIDField(required=False, allow_null=True)
    driver_id = serializers.UUIDField(required=False)
    order_ids = serializers.ListField(
        child=serializers.UUIDField(), min_length=1, max_length=150, required=False
    )
    note = serializers.CharField(max_length=300, required=False, allow_blank=True)


class ReorderSerializer(serializers.Serializer):
    stop_ids = serializers.ListField(child=serializers.UUIDField(), min_length=1, max_length=150)


class CashHandoverInputSerializer(serializers.Serializer):
    handed_amount = serializers.DecimalField(max_digits=14, decimal_places=2, min_value=Decimal("0"))
    note = serializers.CharField(max_length=300, required=False, allow_blank=True)


class CashHandoverSerializer(serializers.ModelSerializer):
    class Meta:
        model = CashHandover
        fields = ["id", "trip", "expected_amount", "handed_amount", "difference", "note", "created_at"]
        read_only_fields = fields


class LiveVehicleSerializer(serializers.Serializer):
    trip_id = serializers.UUIDField()
    vehicle_name = serializers.CharField()
    plate_number = serializers.CharField()
    driver_name = serializers.CharField()
    latitude = serializers.DecimalField(max_digits=9, decimal_places=6)
    longitude = serializers.DecimalField(max_digits=9, decimal_places=6)
    recorded_at = serializers.DateTimeField()
    online = serializers.BooleanField()


class LiveStopSerializer(serializers.ModelSerializer):
    customer_name = serializers.CharField(source="customer.name", read_only=True)
    order_number = serializers.IntegerField(source="order.number", read_only=True)

    class Meta:
        model = DeliveryStop
        fields = [
            "id",
            "trip_id",
            "sequence",
            "status",
            "customer_name",
            "order_number",
            "latitude",
            "longitude",
        ]
        read_only_fields = fields


class LiveSerializer(serializers.Serializer):
    trips = TripSerializer(many=True)
    vehicles = LiveVehicleSerializer(many=True)
    stops = LiveStopSerializer(many=True)


class TrackPointSerializer(serializers.Serializer):
    latitude = serializers.DecimalField(max_digits=9, decimal_places=6)
    longitude = serializers.DecimalField(max_digits=9, decimal_places=6)
    accuracy = serializers.IntegerField()
    recorded_at = serializers.DateTimeField()


# ---------------------------------------------------------------------------------------------- driver


class DriverItemSerializer(serializers.Serializer):
    product_name = serializers.CharField()
    unit = serializers.CharField()
    quantity = serializers.DecimalField(max_digits=12, decimal_places=3)
    is_bonus = serializers.BooleanField()


class DriverStopSerializer(serializers.ModelSerializer):
    """What a driver may see: no prices, no costs; customer details only while the trip is open."""

    order_number = serializers.IntegerField(source="order.number", read_only=True)
    customer = serializers.SerializerMethodField()
    items = serializers.SerializerMethodField()
    amount_to_collect = serializers.SerializerMethodField()

    class Meta:
        model = DeliveryStop
        fields = [
            "id",
            "sequence",
            "status",
            "order_number",
            "customer",
            "items",
            "amount_to_collect",
            "collected_amount",
            "failure_reason",
            "arrived_at",
            "completed_at",
        ]
        read_only_fields = fields

    def _open(self, stop: DeliveryStop) -> bool:
        return stop.trip.status in ("planned", "in_progress")

    def get_customer(self, stop: DeliveryStop) -> dict | None:
        if not self._open(stop):
            return None
        customer = stop.customer
        return {
            "name": customer.name,
            "phone": customer.phone,
            "address": customer.address,
            "latitude": f"{stop.latitude:.6f}" if stop.latitude is not None else None,
            "longitude": f"{stop.longitude:.6f}" if stop.longitude is not None else None,
            "balance": f"{customer.balance:.2f}",
        }

    def get_items(self, stop: DeliveryStop) -> list[dict]:
        if not self._open(stop):
            return []
        return DriverItemSerializer(stop.order.items.all(), many=True).data

    def get_amount_to_collect(self, stop: DeliveryStop) -> str:
        return f"{stop.order.debt_amount:.2f}" if self._open(stop) else "0.00"


class DriverTripSerializer(serializers.ModelSerializer):
    vehicle_name = serializers.SerializerMethodField()
    plate_number = serializers.SerializerMethodField()
    stops_total = serializers.IntegerField(read_only=True, default=0)
    stops_delivered = serializers.IntegerField(read_only=True, default=0)

    class Meta:
        model = DeliveryTrip
        fields = [
            "id",
            "number",
            "date",
            "status",
            "vehicle_name",
            "plate_number",
            "note",
            "started_at",
            "finished_at",
            "stops_total",
            "stops_delivered",
        ]
        read_only_fields = fields

    def get_vehicle_name(self, trip: DeliveryTrip) -> str:
        return trip.vehicle.name if trip.vehicle else ""

    def get_plate_number(self, trip: DeliveryTrip) -> str:
        return format_plate(trip.vehicle.plate_number) if trip.vehicle else ""


class DriverTripDetailSerializer(DriverTripSerializer):
    stops = serializers.SerializerMethodField()

    class Meta(DriverTripSerializer.Meta):
        fields = [*DriverTripSerializer.Meta.fields, "stops"]
        read_only_fields = fields

    def get_stops(self, trip: DeliveryTrip) -> list[dict]:
        stops = (
            trip.stops.exclude(status="skipped")
            .select_related("trip", "customer", "order")
            .prefetch_related("order__items")
            .order_by("sequence")
        )
        return DriverStopSerializer(stops, many=True).data


class DeliverSerializer(serializers.Serializer):
    collected_amount = serializers.DecimalField(
        max_digits=14, decimal_places=2, min_value=Decimal("0"), default=0
    )
    latitude = serializers.DecimalField(
        max_digits=9, decimal_places=6, min_value=-90, max_value=90, required=False
    )
    longitude = serializers.DecimalField(
        max_digits=9, decimal_places=6, min_value=-180, max_value=180, required=False
    )
    accuracy = serializers.FloatField(min_value=0, required=False)

    def validate_accuracy(self, value: float) -> int:
        return min(100_000, round(value))


class FailSerializer(serializers.Serializer):
    reason = serializers.ChoiceField(choices=FailureReason.choices)
    note = serializers.CharField(max_length=300, required=False, allow_blank=True)


class SetLocationSerializer(serializers.Serializer):
    latitude = serializers.DecimalField(max_digits=9, decimal_places=6, min_value=-90, max_value=90)
    longitude = serializers.DecimalField(max_digits=9, decimal_places=6, min_value=-180, max_value=180)
    accuracy = serializers.FloatField(min_value=0, required=False, default=0)

    def validate_accuracy(self, value: float) -> int:
        return min(100_000, round(value))


class ReportCourierSerializer(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField()
    role = serializers.CharField()
    trips = serializers.IntegerField()
    stops_delivered = serializers.IntegerField()
    stops_failed = serializers.IntegerField()
    delivered_total = serializers.DecimalField(max_digits=16, decimal_places=2)
    collected = serializers.DecimalField(max_digits=16, decimal_places=2)
    delivered_kg = serializers.DecimalField(max_digits=14, decimal_places=3)


class ReportProductSerializer(serializers.Serializer):
    courier_id = serializers.UUIDField()
    product_id = serializers.UUIDField()
    product_code = serializers.CharField()
    product_name = serializers.CharField()
    unit = serializers.CharField()
    quantity = serializers.DecimalField(max_digits=14, decimal_places=3)
    amount = serializers.DecimalField(max_digits=16, decimal_places=2)
    orders = serializers.IntegerField()


class ReportDeliverySerializer(serializers.ModelSerializer):
    trip_number = serializers.IntegerField(source="trip.number")
    order_id = serializers.UUIDField(source="order.id")
    order_number = serializers.IntegerField(source="order.number")
    order_total = serializers.DecimalField(source="order.total", max_digits=14, decimal_places=2)
    customer_name = serializers.CharField(source="customer.name")

    class Meta:
        model = DeliveryStop
        fields = [
            "id",
            "trip_number",
            "order_id",
            "order_number",
            "order_total",
            "customer_name",
            "completed_at",
            "collected_amount",
        ]
        read_only_fields = fields


class DeliveryReportSerializer(serializers.Serializer):
    date_from = serializers.DateField()
    date_to = serializers.DateField()
    couriers = ReportCourierSerializer(many=True)
    products = ReportProductSerializer(many=True)
    deliveries = ReportDeliverySerializer(many=True, help_text="Only with `courier`: up to 300, newest first")
