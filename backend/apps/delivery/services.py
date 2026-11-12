"""Delivery: vehicles, trips (reys), stops, the driver's actions and cash handover.

Lock order (extends §3.7): trip → orders (by id) → customer → trip counter. Order rows are locked with
FOR NO KEY UPDATE like everywhere else. Stops change order statuses:
planned trip holds `confirmed` orders → Start → `in_delivery` → Delivered (`delivered`) / Failed (`confirmed`,
back in the queue).
"""

from __future__ import annotations

from collections.abc import Sequence
from datetime import date
from decimal import Decimal

from django.db import IntegrityError, transaction
from django.db.models import Count, DecimalField, ExpressionWrapper, F, Q, Sum
from django.db.models.functions import Coalesce
from django.utils import timezone
from rest_framework.exceptions import NotFound, ValidationError

from apps.agents.models import AgentLastLocation, AgentLocation
from apps.analytics.pipeline import mark_dirty, tashkent_date
from apps.audit.services import record
from apps.core.errors import BusinessError
from apps.core.money import q2, q3
from apps.core.roles import Role
from apps.customers.models import Customer
from apps.debts.models import DebtKind
from apps.debts.services import add_debt_entry, lock_customer
from apps.orders.models import Order, OrderItem, OrderStatus

from . import routing
from .models import (
    CashHandover,
    DeliveryStop,
    DeliveryTrip,
    StopStatus,
    TripCounter,
    TripStatus,
    Vehicle,
)
from .plates import normalize_plate

ZERO2 = Decimal("0.00")
ZERO3 = Decimal("0.000")
MAX_STOPS = 150


# ---------------------------------------------------------------------------------------------- vehicles


def _plate(raw: str) -> str:
    plate = normalize_plate(raw)
    if plate is None:
        raise ValidationError(
            {"plate_number": ["Davlat raqami noto'g'ri. Masalan: 01 A 123 BC yoki 01 123 ABC."]}
        )
    return plate


COURIER_ROLES = (Role.DRIVER, Role.AGENT, Role.SHOP_ADMIN)


def _driver_of(shop_id, driver_id):
    from apps.accounts.models import User

    driver = User.objects.filter(shop_id=shop_id, role__in=COURIER_ROLES, id=driver_id).first()
    if driver is None:
        raise NotFound()
    return driver


@transaction.atomic
def save_vehicle(actor, data: dict, vehicle: Vehicle | None = None, request=None) -> Vehicle:
    data = dict(data)
    if "plate_number" in data:
        data["plate_number"] = _plate(data["plate_number"])
    if "default_driver_id" in data:
        driver_id = data.pop("default_driver_id")
        data["default_driver"] = _driver_of(actor.shop_id, driver_id) if driver_id else None
    old = None
    if vehicle is None:
        vehicle = Vehicle(shop_id=actor.shop_id)
    else:
        vehicle = Vehicle.objects.select_for_update(no_key=True).get(pk=vehicle.pk)
        old = {name: str(getattr(vehicle, name)) for name in data}
    for name, value in data.items():
        setattr(vehicle, name, value)
    try:
        with transaction.atomic():
            vehicle.save()
    except IntegrityError as exc:
        raise ValidationError({"plate_number": ["Bu raqamli faol mashina allaqachon bor."]}) from exc
    record(
        "vehicle.updated" if old else "vehicle.created",
        user=actor,
        obj=vehicle,
        old=old,
        new={name: str(getattr(vehicle, name)) for name in data},
        request=request,
    )
    return vehicle


# ---------------------------------------------------------------------------------------------- weights


def order_weights(order_ids: Sequence) -> dict:
    """kg per order = Σ quantity × product weight (main and bonus lines; products without weight = 0)."""
    rows = (
        OrderItem.objects.filter(order_id__in=list(order_ids))
        .values("order_id")
        .annotate(
            kg=Coalesce(
                Sum(
                    ExpressionWrapper(
                        F("quantity") * Coalesce(F("product__weight_kg"), ZERO3),
                        output_field=DecimalField(max_digits=20, decimal_places=6),
                    )
                ),
                ZERO3,
                output_field=DecimalField(max_digits=20, decimal_places=6),
            )
        )
    )
    return {row["order_id"]: q3(row["kg"]) for row in rows}


# ---------------------------------------------------------------------------------------------- queue


def queue(shop_id, region: str | None = None) -> list[dict]:
    """Confirmed orders that are not on any active stop (ready to plan)."""
    orders = (
        Order.objects.filter(shop_id=shop_id, status=OrderStatus.CONFIRMED)
        .exclude(delivery_stops__is_active=True)
        .select_related("customer")
        .order_by("created_at")
    )
    if region:
        orders = orders.filter(customer__region=region)
    orders = list(orders[:500])
    weights = order_weights([order.id for order in orders])
    return [
        {
            "order_id": order.id,
            "number": order.number,
            "customer_id": order.customer_id,
            "customer_name": order.customer.name,
            "phone": order.customer.phone,
            "address": order.customer.address,
            "region": order.customer.region,
            "latitude": order.customer.latitude,
            "longitude": order.customer.longitude,
            "has_location": order.customer.latitude is not None,
            "total": order.total,
            "debt_amount": order.debt_amount,
            "weight_kg": weights.get(order.id, ZERO3),
            "created_at": order.created_at,
        }
        for order in orders
    ]


# ---------------------------------------------------------------------------------------------- trips


def _next_trip_number(shop_id) -> int:
    TripCounter.objects.bulk_create([TripCounter(shop_id=shop_id)], ignore_conflicts=True)
    counter = TripCounter.objects.select_for_update().get(shop_id=shop_id)
    counter.last_number += 1
    counter.save(update_fields=["last_number"])
    return counter.last_number


def _lock_plannable_orders(shop_id, order_ids: Sequence, *, trip: DeliveryTrip | None = None) -> list[Order]:
    ids = list(dict.fromkeys(order_ids))
    if not ids:
        raise ValidationError({"order_ids": ["Kamida bitta buyurtma tanlang."]})
    if len(ids) > MAX_STOPS:
        raise ValidationError({"order_ids": [f"Bir reysda ko'pi bilan {MAX_STOPS} ta buyurtma."]})
    orders = {
        order.id: order
        for order in Order.objects.select_for_update(no_key=True, of=("self",))
        .select_related("customer")
        .filter(shop_id=shop_id, id__in=ids)
        .order_by("id")
    }
    if len(orders) != len(ids):
        raise NotFound()
    busy = DeliveryStop.objects.filter(order_id__in=ids, is_active=True)
    if trip is not None:
        busy = busy.exclude(trip=trip)
    busy_ids = set(busy.values_list("order_id", flat=True))
    problems = [
        f"#{orders[oid].number}: " + ("boshqa reysda" if oid in busy_ids else "tasdiqlanmagan")
        for oid in ids
        if oid in busy_ids or orders[oid].status != OrderStatus.CONFIRMED
    ]
    if problems:
        raise BusinessError(
            "orders_not_plannable",
            "Ba'zi buyurtmalarni reysga qo'shib bo'lmaydi.",
            fields={"order_ids": problems},
        )
    return [orders[oid] for oid in ids]


def _write_stops(trip: DeliveryTrip, orders: list[Order]) -> None:
    weights = order_weights([order.id for order in orders])
    DeliveryStop.objects.bulk_create(
        [
            DeliveryStop(
                shop_id=trip.shop_id,
                trip=trip,
                order=order,
                customer=order.customer,
                sequence=index + 1,
                weight_kg=weights.get(order.id, ZERO3),
                latitude=order.customer.latitude,
                longitude=order.customer.longitude,
            )
            for index, order in enumerate(orders)
        ]
    )
    trip.planned_weight_kg = sum(weights.values(), ZERO3)


def _check_vehicle_and_driver(shop_id, vehicle_id, driver_id) -> tuple[Vehicle | None, object]:
    """The vehicle is optional: agents and the shop admin may deliver with their own transport."""
    vehicle = None
    if vehicle_id is not None:
        vehicle = Vehicle.objects.filter(shop_id=shop_id, id=vehicle_id).first()
        if vehicle is None:
            raise NotFound()
        if not vehicle.is_active:
            raise ValidationError({"vehicle_id": ["Mashina faol emas."]})
    driver = _driver_of(shop_id, driver_id)
    if not driver.is_active:
        raise ValidationError({"driver_id": ["Yetkazuvchi bloklangan."]})
    return vehicle, driver


@transaction.atomic
def create_trip(actor, data: dict, request=None) -> DeliveryTrip:
    vehicle, driver = _check_vehicle_and_driver(actor.shop_id, data.get("vehicle_id"), data["driver_id"])
    orders = _lock_plannable_orders(actor.shop_id, data["order_ids"])
    trip = DeliveryTrip(
        shop_id=actor.shop_id,
        number=_next_trip_number(actor.shop_id),
        date=data["date"],
        vehicle=vehicle,
        driver=driver,
        note=(data.get("note") or "")[:300],
        created_by=actor,
    )
    trip.save()
    _write_stops(trip, orders)
    trip.save(update_fields=["planned_weight_kg", "updated_at"])
    record(
        "trip.created",
        user=actor,
        obj=trip,
        new={"number": trip.number, "orders": [o.number for o in orders], "driver": driver.username},
        request=request,
    )
    _notify_courier(trip)
    return trip


def _lock_trip(shop_id, trip_id, *, driver=None) -> DeliveryTrip:
    queryset = DeliveryTrip.objects.select_for_update(no_key=True).filter(shop_id=shop_id, id=trip_id)
    if driver is not None:
        queryset = queryset.filter(driver=driver)
    trip = queryset.first()
    if trip is None:
        raise NotFound()
    return trip


def _require_planned(trip: DeliveryTrip) -> None:
    if trip.status != TripStatus.PLANNED:
        raise BusinessError("trip_not_planned", "Faqat rejalashtirilgan reysni o'zgartirish mumkin.")


@transaction.atomic
def update_trip(actor, trip_id, data: dict, request=None) -> DeliveryTrip:
    trip = _lock_trip(actor.shop_id, trip_id)
    _require_planned(trip)
    old = {"vehicle": str(trip.vehicle_id), "driver": str(trip.driver_id), "date": str(trip.date)}
    old_driver = trip.driver_id
    if "vehicle_id" in data or "driver_id" in data:
        vehicle, driver = _check_vehicle_and_driver(
            actor.shop_id, data.get("vehicle_id", trip.vehicle_id), data.get("driver_id", trip.driver_id)
        )
        trip.vehicle, trip.driver = vehicle, driver
    if "date" in data:
        trip.date = data["date"]
    if "note" in data:
        trip.note = (data["note"] or "")[:300]
    if "order_ids" in data:
        orders = _lock_plannable_orders(actor.shop_id, data["order_ids"], trip=trip)
        current = list(trip.stops.filter(is_active=True).order_by("sequence"))
        kept_ids = [stop.order_id for stop in current if stop.order_id in {o.id for o in orders}]
        new_orders = [o for o in orders if o.id not in set(kept_ids)]
        trip.stops.all().delete()  # planned trip: stops carry no history yet
        by_id = {o.id: o for o in orders}
        _write_stops(trip, [by_id[oid] for oid in kept_ids] + new_orders)
    trip.save()
    record(
        "trip.updated",
        user=actor,
        obj=trip,
        old=old,
        new={"vehicle": str(trip.vehicle_id), "driver": str(trip.driver_id), "date": str(trip.date)},
        request=request,
    )
    if trip.driver_id != old_driver:
        _notify_courier(trip)
    return trip


@transaction.atomic
def reorder(actor, trip_id, stop_ids: Sequence, request=None) -> DeliveryTrip:
    trip = _lock_trip(actor.shop_id, trip_id)
    _require_planned(trip)
    stops = {stop.id: stop for stop in trip.stops.all()}
    if set(stop_ids) != set(stops) or len(stop_ids) != len(stops):
        raise ValidationError({"stop_ids": ["Reysdagi barcha bekatlarni bir martadan yuboring."]})
    for index, stop_id in enumerate(stop_ids):
        stops[stop_id].sequence = index + 1
    DeliveryStop.objects.bulk_update(stops.values(), ["sequence"])
    return trip


@transaction.atomic
def auto_order(actor, trip_id, request=None) -> DeliveryTrip:
    """Greedy nearest neighbour from the shop's location; stops without a pin go last."""
    trip = _lock_trip(actor.shop_id, trip_id)
    _require_planned(trip)
    shop = trip.shop
    start = (float(shop.latitude), float(shop.longitude)) if shop.latitude is not None else None
    stops = list(trip.stops.order_by("sequence"))
    keys = routing.nearest_neighbour(
        start,
        [
            routing.Point(
                stop.id,
                float(stop.latitude) if stop.latitude is not None else None,
                float(stop.longitude) if stop.longitude is not None else None,
            )
            for stop in stops
        ],
    )
    by_id = {stop.id: stop for stop in stops}
    for index, key in enumerate(keys):
        by_id[key].sequence = index + 1
    DeliveryStop.objects.bulk_update(stops, ["sequence"])
    return trip


@transaction.atomic
def cancel_trip(actor, trip_id, request=None) -> DeliveryTrip:
    trip = _lock_trip(actor.shop_id, trip_id)
    _require_planned(trip)
    trip.status = TripStatus.CANCELLED
    trip.finished_at = timezone.now()
    trip.save(update_fields=["status", "finished_at", "updated_at"])
    trip.stops.update(is_active=False, status=StopStatus.SKIPPED)
    record("trip.cancelled", user=actor, obj=trip, new={"number": trip.number}, request=request)
    return trip


def release_order(order: Order) -> None:
    """Order cancelled: drop it from a planned trip (orders on a started trip cannot be cancelled)."""
    stop = (
        DeliveryStop.objects.select_related("trip")
        .filter(order=order, is_active=True, trip__status=TripStatus.PLANNED)
        .first()
    )
    if stop is None:
        return
    trip = stop.trip
    stop.is_active = False
    stop.status = StopStatus.SKIPPED
    stop.save(update_fields=["is_active", "status", "updated_at"])
    trip.planned_weight_kg = max(ZERO3, trip.planned_weight_kg - stop.weight_kg)
    trip.save(update_fields=["planned_weight_kg", "updated_at"])


# ---------------------------------------------------------------------------------------------- driver


def _finish_if_done(trip: DeliveryTrip) -> None:
    """The trip completes when no stop is still pending or arrived."""
    if not trip.stops.filter(status__in=(StopStatus.PENDING, StopStatus.ARRIVED)).exists():
        trip.status = TripStatus.COMPLETED
        trip.finished_at = timezone.now()
        trip.save(update_fields=["status", "finished_at", "updated_at"])


@transaction.atomic
def start_trip(driver, trip_id, request=None) -> DeliveryTrip:
    trip = _lock_trip(driver.shop_id, trip_id, driver=driver)
    if trip.status != TripStatus.PLANNED:
        raise BusinessError("trip_not_planned", "Reys allaqachon boshlangan yoki yopilgan.")
    stops = list(trip.stops.filter(is_active=True))
    if not stops:
        raise BusinessError("trip_empty", "Reysda buyurtma yo'q.")
    order_ids = sorted(stop.order_id for stop in stops)
    orders = list(Order.objects.select_for_update(no_key=True).filter(id__in=order_ids).order_by("id"))
    if any(order.status != OrderStatus.CONFIRMED for order in orders):
        raise BusinessError("orders_changed", "Reysdagi buyurtmalar o'zgargan. Admin bilan bog'laning.")
    Order.objects.filter(id__in=order_ids).update(status=OrderStatus.IN_DELIVERY, updated_at=timezone.now())
    trip.status = TripStatus.IN_PROGRESS
    trip.started_at = timezone.now()
    trip.save(update_fields=["status", "started_at", "updated_at"])
    record("trip.started", user=driver, obj=trip, new={"number": trip.number}, request=request)
    return trip


def _lock_stop(driver, stop_id) -> DeliveryStop:
    """Lock trip → stop (the same order as the admin's trip operations), then check both states."""
    trip_id = (
        DeliveryStop.objects.filter(shop_id=driver.shop_id, id=stop_id, trip__driver=driver)
        .values_list("trip_id", flat=True)
        .first()
    )
    if trip_id is None:
        raise NotFound()
    trip = _lock_trip(driver.shop_id, trip_id, driver=driver)
    stop = DeliveryStop.objects.select_for_update(no_key=True).get(pk=stop_id)
    stop.trip = trip
    if trip.status != TripStatus.IN_PROGRESS:
        raise BusinessError("trip_not_started", "Avval reysni boshlang.")
    if stop.status not in (StopStatus.PENDING, StopStatus.ARRIVED):
        raise BusinessError("stop_closed", "Bu bekat allaqachon yopilgan.")
    return stop


@transaction.atomic
def arrive(driver, stop_id) -> DeliveryStop:
    stop = _lock_stop(driver, stop_id)
    stop.status = StopStatus.ARRIVED
    stop.arrived_at = timezone.now()
    stop.save(update_fields=["status", "arrived_at", "updated_at"])
    return stop


@transaction.atomic
def deliver(driver, stop_id, data: dict, request=None) -> DeliveryStop:
    """Delivered: order → delivered, cash collected → PAYMENT entry linked to the order, GPS proof stored."""
    stop = _lock_stop(driver, stop_id)
    trip = stop.trip
    order = Order.objects.select_for_update(no_key=True).get(pk=stop.order_id)
    customer = lock_customer(order.shop_id, order.customer_id)
    collected = q2(data.get("collected_amount") or 0)
    if collected < 0 or collected > order.debt_amount:
        raise ValidationError(
            {"collected_amount": [f"0 dan {order.debt_amount:f} so'mgacha (shu buyurtma qarzi) kiriting."]}
        )
    now = timezone.now()
    if collected > 0:
        add_debt_entry(
            customer,
            DebtKind.PAYMENT,
            collected,
            user=driver,
            note=f"Yetkazishda olindi: #{order.number}",
            order=order,
        )
        order.paid_amount += collected
        order.debt_amount -= collected
    order.status = OrderStatus.DELIVERED
    order.delivered_at = now
    order.save(update_fields=["status", "delivered_at", "paid_amount", "debt_amount", "updated_at"])
    stop.status = StopStatus.DELIVERED
    stop.completed_at = now
    stop.collected_amount = collected
    if data.get("latitude") is not None and data.get("longitude") is not None:
        stop.delivered_latitude = data["latitude"]
        stop.delivered_longitude = data["longitude"]
        stop.delivered_accuracy = data.get("accuracy")
    stop.save()
    record(
        "trip.stop_delivered",
        user=driver,
        obj=order,
        new={"trip": trip.number, "collected": collected, "balance": customer.balance},
        request=request,
    )
    mark_dirty(order.shop_id, tashkent_date(order.created_at))
    _finish_if_done(trip)
    return stop


@transaction.atomic
def fail(driver, stop_id, reason: str, note: str = "", request=None) -> DeliveryStop:
    """Not delivered: the order goes back to `confirmed` (the planning queue)."""
    stop = _lock_stop(driver, stop_id)
    trip = stop.trip
    order = Order.objects.select_for_update(no_key=True).get(pk=stop.order_id)
    order.status = OrderStatus.CONFIRMED
    order.save(update_fields=["status", "updated_at"])
    stop.status = StopStatus.FAILED
    stop.is_active = False
    stop.failure_reason = reason
    stop.note = note[:300]
    stop.completed_at = timezone.now()
    stop.save()
    record(
        "trip.stop_failed",
        user=driver,
        obj=order,
        new={"trip": trip.number, "reason": reason},
        request=request,
    )
    _finish_if_done(trip)
    return stop


@transaction.atomic
def set_customer_location(driver, stop_id, latitude, longitude, accuracy, request=None) -> Customer:
    stop = _lock_stop(driver, stop_id)
    customer = Customer.objects.select_for_update(no_key=True).get(pk=stop.customer_id)
    old = {"latitude": customer.latitude, "longitude": customer.longitude}
    customer.latitude, customer.longitude, customer.location_accuracy = latitude, longitude, accuracy
    customer.save(update_fields=["latitude", "longitude", "location_accuracy", "updated_at"])
    stop.latitude, stop.longitude = latitude, longitude
    stop.save(update_fields=["latitude", "longitude", "updated_at"])
    record(
        "customer.location_set_by_driver",
        user=driver,
        obj=customer,
        old=old,
        new={"latitude": latitude, "longitude": longitude, "accuracy": accuracy},
        request=request,
    )
    return customer


# ---------------------------------------------------------------------------------------------- cash


@transaction.atomic
def cash_handover(actor, trip_id, handed_amount: Decimal, note: str = "", request=None) -> CashHandover:
    trip = _lock_trip(actor.shop_id, trip_id)
    if trip.status != TripStatus.COMPLETED:
        raise BusinessError("trip_not_completed", "Kassa reys yakunlangandan keyin topshiriladi.")
    if CashHandover.objects.filter(trip=trip).exists():
        raise BusinessError("cash_already_handed", "Bu reys bo'yicha kassa allaqachon qabul qilingan.")
    expected = trip.stops.aggregate(s=Coalesce(Sum("collected_amount"), ZERO2))["s"]
    handed = q2(handed_amount)
    handover = CashHandover.objects.create(
        shop_id=trip.shop_id,
        trip=trip,
        driver=trip.driver,
        expected_amount=expected,
        handed_amount=handed,
        difference=handed - expected,
        note=note[:300],
        received_by=actor,
    )
    record(
        "trip.cash_handover",
        user=actor,
        obj=trip,
        new={"expected": expected, "handed": handed, "difference": handover.difference},
        request=request,
    )
    return handover


def _notify_courier(trip: DeliveryTrip) -> None:
    """The courier gets the trip in Telegram (stops, phones, map links) once the change commits."""
    from apps.telegram_bot.tasks import notify_trip_assigned

    trip_id = str(trip.id)
    transaction.on_commit(lambda: notify_trip_assigned.delay(trip_id))


# ---------------------------------------------------------------------------------------------- reading


def trips_with_progress(queryset):
    return queryset.select_related("vehicle", "driver").annotate(
        stops_total=Count("stops", filter=~Q(stops__status=StopStatus.SKIPPED)),
        stops_delivered=Count("stops", filter=Q(stops__status=StopStatus.DELIVERED)),
        stops_failed=Count("stops", filter=Q(stops__status=StopStatus.FAILED)),
        delivered_kg=Coalesce(
            Sum("stops__weight_kg", filter=Q(stops__status=StopStatus.DELIVERED)),
            ZERO3,
            output_field=DecimalField(max_digits=14, decimal_places=3),
        ),
        collected=Coalesce(
            Sum("stops__collected_amount"), ZERO2, output_field=DecimalField(max_digits=16, decimal_places=2)
        ),
    )


def live(shop_id, day: date) -> dict:
    trips = list(
        trips_with_progress(
            DeliveryTrip.objects.filter(shop_id=shop_id, date=day).exclude(status=TripStatus.CANCELLED)
        )
        .select_related("cash_handover")  # TripSerializer reads it: one join instead of a query per trip
        .order_by("number")
    )
    driver_ids = {trip.driver_id for trip in trips}
    positions = {
        row.agent_id: row
        for row in AgentLastLocation.objects.filter(shop_id=shop_id, agent_id__in=driver_ids)
    }
    now = timezone.now()
    vehicles = []
    for trip in trips:
        position = positions.get(trip.driver_id)
        if trip.status == TripStatus.IN_PROGRESS and position is not None:
            vehicles.append(
                {
                    "trip_id": trip.id,
                    "vehicle_name": trip.vehicle.name if trip.vehicle else "",
                    "plate_number": trip.vehicle.plate_number if trip.vehicle else "",
                    "driver_name": trip.driver.full_name or trip.driver.username,
                    "latitude": position.latitude,
                    "longitude": position.longitude,
                    "recorded_at": position.recorded_at,
                    "online": (now - position.recorded_at).total_seconds() <= 300,
                }
            )
    stops = (
        DeliveryStop.objects.filter(trip__in=trips)
        .select_related("customer", "order")
        .order_by("trip", "sequence")
    )
    return {"trips": trips, "vehicles": vehicles, "stops": list(stops)}


def track(shop_id, trip: DeliveryTrip) -> list[dict]:
    if trip.started_at is None:
        return []
    end = trip.finished_at or timezone.now()
    points = AgentLocation.objects.filter(
        shop_id=shop_id, agent_id=trip.driver_id, recorded_at__gte=trip.started_at, recorded_at__lte=end
    ).order_by("recorded_at")[:3000]
    return [
        {
            "latitude": p.latitude,
            "longitude": p.longitude,
            "accuracy": p.accuracy,
            "recorded_at": p.recorded_at,
        }
        for p in points
    ]


def customer_balances(customer_ids) -> dict:
    return dict(Customer.objects.filter(id__in=list(customer_ids)).values_list("id", "balance"))


def delivery_report(shop_id, date_from: date, date_to: date, courier_id=None) -> dict:
    """Who delivered what: per courier (driver, agent or shop admin) — trips, delivered and failed stops,
    value delivered, cash collected — and the products each one delivered, for trips dated in the range.
    With `courier_id`, also that courier's delivered orders."""
    trips = DeliveryTrip.objects.filter(shop_id=shop_id, date__range=(date_from, date_to)).exclude(
        status=TripStatus.CANCELLED
    )
    if courier_id:
        trips = trips.filter(driver_id=courier_id)
    delivered = Q(stops__status=StopStatus.DELIVERED)
    couriers = list(
        trips.values("driver_id", "driver__full_name", "driver__username", "driver__role")
        .annotate(
            trips=Count("id", distinct=True),
            stops_delivered=Count("stops", filter=delivered),
            stops_failed=Count("stops", filter=Q(stops__status=StopStatus.FAILED)),
            delivered_total=Coalesce(Sum("stops__order__total", filter=delivered), ZERO2),
            collected=Coalesce(Sum("stops__collected_amount"), ZERO2),
            delivered_kg=Coalesce(Sum("stops__weight_kg", filter=delivered), ZERO3),
        )
        .order_by("-stops_delivered", "driver__full_name")
    )
    # One join path stop → order → items: each delivered order counts once, for the courier who delivered it.
    products = list(
        DeliveryStop.objects.filter(trip__in=trips, status=StopStatus.DELIVERED)
        .values(
            courier_id=F("trip__driver_id"),
            product_id=F("order__items__product_id"),
            product_code=F("order__items__product_code"),
            product_name=F("order__items__product_name"),
            unit=F("order__items__unit"),
        )
        .annotate(
            quantity=Sum(F("order__items__quantity") - F("order__items__returned_quantity")),
            amount=Coalesce(Sum("order__items__line_total"), ZERO2),
            orders=Count("order_id", distinct=True),
        )
        .order_by("courier_id", "-quantity", "product_name")
    )
    deliveries = []
    if courier_id:
        deliveries = list(
            DeliveryStop.objects.filter(trip__in=trips, status=StopStatus.DELIVERED)
            .select_related("order", "customer", "trip")
            .order_by("-completed_at")[:300]
        )
    return {
        "date_from": date_from,
        "date_to": date_to,
        "couriers": [
            {
                "id": row["driver_id"],
                "name": row["driver__full_name"] or row["driver__username"],
                "role": row["driver__role"],
                **{
                    key: row[key]
                    for key in (
                        "trips",
                        "stops_delivered",
                        "stops_failed",
                        "delivered_total",
                        "collected",
                        "delivered_kg",
                    )
                },
            }
            for row in couriers
        ],
        "products": products,
        "deliveries": deliveries,
    }
