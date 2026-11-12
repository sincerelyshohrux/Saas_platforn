import django_filters
from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.agents.serializers import LocationInputSerializer
from apps.agents.services import record_location
from apps.core.dates import TASHKENT
from apps.core.idempotency import idempotent
from apps.core.permissions import IsCourier, IsFieldUser, IsShopAdmin

from . import services
from .models import DeliveryStop, DeliveryTrip, TripStatus, Vehicle
from .serializers import (
    CashHandoverInputSerializer,
    CashHandoverSerializer,
    DeliverSerializer,
    DeliveryReportSerializer,
    DriverStopSerializer,
    DriverTripDetailSerializer,
    DriverTripSerializer,
    FailSerializer,
    LiveSerializer,
    QueueOrderSerializer,
    ReorderSerializer,
    SetLocationSerializer,
    TrackPointSerializer,
    TripDetailSerializer,
    TripSerializer,
    TripUpdateSerializer,
    TripWriteSerializer,
    VehicleSerializer,
    VehicleWriteSerializer,
)

DATE_PARAM = OpenApiParameter("date", str, description="YYYY-MM-DD (Tashkent). Default: today.")


def _date(request):
    raw = request.query_params.get("date")
    if not raw:
        return timezone.localdate(timezone=TASHKENT)
    try:
        return serializers.DateField().to_internal_value(raw)
    except serializers.ValidationError as exc:
        raise serializers.ValidationError({"date": exc.detail}) from exc


# ---------------------------------------------------------------------------------------------- admin


class VehicleViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    """Vehicles of the shop. DELETE deactivates."""

    permission_classes = [IsShopAdmin]
    serializer_class = VehicleSerializer
    pagination_class = None
    filter_backends = []
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Vehicle.objects.none()
        return (
            Vehicle.objects.filter(shop_id=self.request.user.shop_id)
            .select_related("default_driver")
            .order_by("-is_active", "name", "plate_number")
        )

    def _respond(self, vehicle, code=status.HTTP_200_OK):
        return Response(VehicleSerializer(self.get_queryset().get(pk=vehicle.pk)).data, status=code)

    @extend_schema(request=VehicleWriteSerializer, responses={201: VehicleSerializer})
    def create(self, request, *args, **kwargs):
        serializer = VehicleWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return self._respond(
            services.save_vehicle(request.user, serializer.validated_data, request=request), 201
        )

    @extend_schema(request=VehicleWriteSerializer, responses={200: VehicleSerializer})
    def partial_update(self, request, *args, **kwargs):
        vehicle = self.get_object()
        serializer = VehicleWriteSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        return self._respond(services.save_vehicle(request.user, serializer.validated_data, vehicle, request))

    def update(self, request, *args, **kwargs):
        if not kwargs.get("partial"):
            return self.http_method_not_allowed(request, *args, **kwargs)
        return super().update(request, *args, **kwargs)

    @extend_schema(responses={200: VehicleSerializer})
    def destroy(self, request, *args, **kwargs):
        vehicle = services.save_vehicle(request.user, {"is_active": False}, self.get_object(), request)
        return self._respond(vehicle)


class QueueView(APIView):
    permission_classes = [IsShopAdmin]

    @extend_schema(
        parameters=[OpenApiParameter("region", str, description="Region code")],
        responses={200: QueueOrderSerializer(many=True)},
    )
    def get(self, request):
        rows = services.queue(request.user.shop_id, request.query_params.get("region") or None)
        return Response(QueueOrderSerializer(rows, many=True).data)


class TripFilter(django_filters.FilterSet):
    date = django_filters.DateFilter()
    status = django_filters.ChoiceFilter(choices=TripStatus.choices)
    driver = django_filters.UUIDFilter(field_name="driver_id")

    class Meta:
        model = DeliveryTrip
        fields = ["date", "status"]


class TripViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    permission_classes = [IsShopAdmin]
    filterset_class = TripFilter
    filter_backends = [django_filters.rest_framework.DjangoFilterBackend]
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return DeliveryTrip.objects.none()
        queryset = DeliveryTrip.objects.filter(shop_id=self.request.user.shop_id)
        return (
            services.trips_with_progress(queryset)
            .select_related("cash_handover")
            .order_by("-date", "-number")
        )

    def get_serializer_class(self):
        return TripSerializer if self.action == "list" else TripDetailSerializer

    def _detail(self, trip, code=status.HTTP_200_OK):
        return Response(TripDetailSerializer(self.get_queryset().get(pk=trip.pk)).data, status=code)

    @extend_schema(request=TripWriteSerializer, responses={201: TripDetailSerializer})
    def create(self, request, *args, **kwargs):
        serializer = TripWriteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return self._detail(services.create_trip(request.user, serializer.validated_data, request), 201)

    @extend_schema(request=TripUpdateSerializer, responses={200: TripDetailSerializer})
    def partial_update(self, request, *args, **kwargs):
        trip = self.get_object()
        serializer = TripUpdateSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        return self._detail(services.update_trip(request.user, trip.id, serializer.validated_data, request))

    def update(self, request, *args, **kwargs):
        if not kwargs.get("partial"):
            return self.http_method_not_allowed(request, *args, **kwargs)
        return super().update(request, *args, **kwargs)

    @extend_schema(request=ReorderSerializer, responses={200: TripDetailSerializer})
    @action(detail=True, methods=["post"])
    def reorder(self, request, pk=None):
        serializer = ReorderSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        trip = services.reorder(
            request.user, self.get_object().id, serializer.validated_data["stop_ids"], request
        )
        return self._detail(trip)

    @extend_schema(request=None, responses={200: TripDetailSerializer})
    @action(detail=True, methods=["post"], url_path="auto-order")
    def auto_order(self, request, pk=None):
        return self._detail(services.auto_order(request.user, self.get_object().id, request))

    @extend_schema(request=None, responses={200: TripDetailSerializer})
    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        return self._detail(services.cancel_trip(request.user, self.get_object().id, request))

    @extend_schema(request=CashHandoverInputSerializer, responses={201: CashHandoverSerializer})
    @action(detail=True, methods=["post"], url_path="cash-handover")
    def cash_handover(self, request, pk=None):
        serializer = CashHandoverInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        handover = services.cash_handover(
            request.user,
            self.get_object().id,
            serializer.validated_data["handed_amount"],
            serializer.validated_data.get("note", ""),
            request,
        )
        return Response(CashHandoverSerializer(handover).data, status=status.HTTP_201_CREATED)

    @extend_schema(responses={200: TrackPointSerializer(many=True)})
    @action(detail=True, methods=["get"])
    def track(self, request, pk=None):
        return Response(
            TrackPointSerializer(services.track(request.user.shop_id, self.get_object()), many=True).data
        )


class LiveView(APIView):
    """Delivery map: today's trips with progress, vehicles' last positions, every stop."""

    permission_classes = [IsShopAdmin]

    @extend_schema(parameters=[DATE_PARAM], responses={200: LiveSerializer})
    def get(self, request):
        return Response(LiveSerializer(services.live(request.user.shop_id, _date(request))).data)


class ReportView(APIView):
    """Who delivered what in a date range (trip dates, Tashkent). Default: this month."""

    permission_classes = [IsShopAdmin]

    @extend_schema(
        parameters=[
            OpenApiParameter("date_from", str, description="YYYY-MM-DD. Default: first day of this month."),
            OpenApiParameter("date_to", str, description="YYYY-MM-DD. Default: today."),
            OpenApiParameter("courier", str, description="Courier user id: adds their delivered orders."),
        ],
        responses=DeliveryReportSerializer,
    )
    def get(self, request):
        params = ReportQuerySerializer(data=request.query_params)
        params.is_valid(raise_exception=True)
        today = timezone.localdate(timezone=TASHKENT)
        date_from = params.validated_data.get("date_from") or today.replace(day=1)
        date_to = params.validated_data.get("date_to") or today
        if date_from > date_to:
            raise serializers.ValidationError({"date_to": ["Tugash sanasi boshlanishdan oldin."]})
        if (date_to - date_from).days > 366:
            raise serializers.ValidationError({"date_from": ["Ko'pi bilan 1 yillik oraliq."]})
        report = services.delivery_report(
            request.user.shop_id, date_from, date_to, params.validated_data.get("courier")
        )
        return Response(DeliveryReportSerializer(report).data)


class ReportQuerySerializer(serializers.Serializer):
    date_from = serializers.DateField(required=False)
    date_to = serializers.DateField(required=False)
    courier = serializers.UUIDField(required=False)


# ---------------------------------------------------------------------------------------------- driver


class DriverTripViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """The courier's own trips only (others → 404): drivers, agents and the shop admin."""

    permission_classes = [IsCourier]
    pagination_class = None
    filter_backends = []

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return DeliveryTrip.objects.none()
        queryset = DeliveryTrip.objects.filter(shop_id=self.request.user.shop_id, driver=self.request.user)
        queryset = services.trips_with_progress(queryset).exclude(status=TripStatus.CANCELLED)
        if self.action == "list":
            queryset = queryset.filter(date=_date(self.request))
        return queryset.order_by("number")

    def get_serializer_class(self):
        return DriverTripSerializer if self.action == "list" else DriverTripDetailSerializer

    @extend_schema(parameters=[DATE_PARAM])
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    @extend_schema(request=None, responses={200: DriverTripDetailSerializer})
    @action(detail=True, methods=["post"])
    def start(self, request, pk=None):
        trip = services.start_trip(request.user, self.get_object().id, request)
        return Response(DriverTripDetailSerializer(self.get_queryset().get(pk=trip.pk)).data)


class _DriverStopView(APIView):
    permission_classes = [IsCourier]

    def stop_data(self, stop):
        stop = DeliveryStop.objects.select_related("trip", "customer", "order").get(pk=stop.pk)
        return DriverStopSerializer(stop).data


class ArriveView(_DriverStopView):
    @extend_schema(request=None, responses={200: DriverStopSerializer})
    def post(self, request, stop_id):
        return Response(self.stop_data(services.arrive(request.user, stop_id)))


class DeliverView(_DriverStopView):
    @extend_schema(request=DeliverSerializer, responses={200: DriverStopSerializer})
    @idempotent
    def post(self, request, stop_id):
        serializer = DeliverSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return Response(
            self.stop_data(services.deliver(request.user, stop_id, serializer.validated_data, request))
        )


class FailView(_DriverStopView):
    @extend_schema(request=FailSerializer, responses={200: DriverStopSerializer})
    def post(self, request, stop_id):
        serializer = FailSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        return Response(
            self.stop_data(
                services.fail(request.user, stop_id, data["reason"], data.get("note", ""), request)
            )
        )


class SetLocationView(_DriverStopView):
    @extend_schema(request=SetLocationSerializer, responses={200: DriverStopSerializer})
    def post(self, request, stop_id):
        serializer = SetLocationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        services.set_customer_location(
            request.user, stop_id, data["latitude"], data["longitude"], data["accuracy"], request
        )
        stop = DeliveryStop.objects.get(pk=stop_id)
        return Response(self.stop_data(stop))


class DriverLocationView(APIView):
    """Same GPS store as agents (partitioned table)."""

    permission_classes = [IsFieldUser]

    @extend_schema(request=LocationInputSerializer, responses={204: None})
    def post(self, request):
        serializer = LocationInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        record_location(
            request.user, data["latitude"], data["longitude"], data["accuracy"], data.get("recorded_at")
        )
        return Response(status=status.HTTP_204_NO_CONTENT)
