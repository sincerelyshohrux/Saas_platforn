from django.utils import timezone
from drf_spectacular.utils import OpenApiParameter, extend_schema, inline_serializer
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.services import reset_password
from apps.core.dates import TASHKENT
from apps.core.permissions import IsFieldUser, IsShopAdmin
from apps.core.roles import Role

from . import services
from .serializers import (
    ActiveAgentSerializer,
    AgentCreatedSerializer,
    AgentCreateSerializer,
    AgentReportSerializer,
    AgentSerializer,
    AgentStatsSerializer,
    AgentUpdateSerializer,
    LiveLocationSerializer,
    LocationInputSerializer,
    MonthQuerySerializer,
    RoutePointSerializer,
)

MONTH_PARAM = OpenApiParameter("month", str, description="YYYY-MM (Tashkent). Default: current month.")


def _month(request) -> str | None:
    query = MonthQuerySerializer(data=request.query_params)
    query.is_valid(raise_exception=True)
    return query.validated_data.get("month")


class AgentViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """Agents of the caller's shop (shop admin only). No DELETE: block instead."""

    permission_classes = [IsShopAdmin]
    serializer_class = AgentSerializer
    role = Role.AGENT
    search_fields = ["username", "full_name", "phone"]
    ordering_fields = ["full_name", "username", "created_at"]
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return services.agents_of(None).none()
        queryset = services.agents_of(self.request.user.shop_id, self.role).select_related("last_location")
        active = self.request.query_params.get("is_active")
        if active in ("true", "false"):
            queryset = queryset.filter(is_active=active == "true")
        return queryset.order_by("-is_active", "full_name", "username")

    @extend_schema(request=AgentCreateSerializer, responses={201: AgentCreatedSerializer})
    def create(self, request, *args, **kwargs):
        serializer = AgentCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        agent, temp_password = services.create_agent(
            request.user, serializer.validated_data, request, role=self.role
        )
        return Response(
            {"agent": AgentSerializer(agent).data, "temp_password": temp_password},
            status=status.HTTP_201_CREATED,
        )

    @extend_schema(request=AgentUpdateSerializer, responses={200: AgentSerializer})
    def partial_update(self, request, *args, **kwargs):
        agent = self.get_object()
        serializer = AgentUpdateSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        agent = services.update_agent(agent, dict(serializer.validated_data), request.user, request)
        return Response(AgentSerializer(self.get_queryset().get(pk=agent.pk)).data)

    def update(self, request, *args, **kwargs):
        if not kwargs.get("partial"):
            return self.http_method_not_allowed(request, *args, **kwargs)
        return super().update(request, *args, **kwargs)

    @extend_schema(
        request=None,
        responses={200: inline_serializer("AgentTempPassword", {"temp_password": serializers.CharField()})},
    )
    @action(detail=True, methods=["post"], url_path="reset-password")
    def reset_password(self, request, pk=None):
        return Response({"temp_password": reset_password(self.get_object(), request.user, request)})

    @extend_schema(request=None, responses={200: AgentSerializer})
    @action(detail=True, methods=["post"], url_path="toggle-active")
    def toggle_active(self, request, pk=None):
        agent = services.toggle_agent(self.get_object(), request.user, request)
        return Response(AgentSerializer(self.get_queryset().get(pk=agent.pk)).data)

    @extend_schema(parameters=[MONTH_PARAM], responses={200: AgentReportSerializer})
    @action(detail=True, methods=["get"])
    def report(self, request, pk=None):
        data = services.agent_report(request.user.shop_id, self.get_object(), _month(request))
        return Response(AgentReportSerializer(data).data)

    @extend_schema(
        parameters=[OpenApiParameter("date", str, description="YYYY-MM-DD (Tashkent). Default: today.")],
        responses={200: RoutePointSerializer(many=True)},
    )
    @action(detail=True, methods=["get"])
    def route(self, request, pk=None):
        field = serializers.DateField()
        raw = request.query_params.get("date")
        try:
            day = field.to_internal_value(raw) if raw else timezone.localdate(timezone=TASHKENT)
        except serializers.ValidationError as exc:
            raise serializers.ValidationError({"date": exc.detail}) from exc
        points = services.route(request.user.shop_id, self.get_object(), day)
        return Response(RoutePointSerializer(points, many=True).data)


class AgentStatsView(APIView):
    permission_classes = [IsShopAdmin]

    @extend_schema(parameters=[MONTH_PARAM], responses={200: AgentStatsSerializer(many=True)})
    def get(self, request):
        rows = services.monthly_stats(request.user.shop_id, _month(request))
        return Response(AgentStatsSerializer(rows, many=True).data)


class ActiveAgentsView(APIView):
    permission_classes = [IsShopAdmin]

    @extend_schema(responses={200: ActiveAgentSerializer(many=True)})
    def get(self, request):
        return Response(ActiveAgentSerializer(services.active_agents(request.user.shop_id), many=True).data)


class LiveLocationsView(APIView):
    permission_classes = [IsShopAdmin]

    @extend_schema(responses={200: LiveLocationSerializer(many=True)})
    def get(self, request):
        return Response(LiveLocationSerializer(services.live_locations(request.user.shop_id), many=True).data)


class LocationPingView(APIView):
    """Agent device → server, every 60 s while the app is open. Pings < 30 s apart are ignored."""

    permission_classes = [IsFieldUser]

    @extend_schema(request=LocationInputSerializer, responses={204: None})
    def post(self, request):
        serializer = LocationInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        services.record_location(
            request.user, data["latitude"], data["longitude"], data["accuracy"], data.get("recorded_at")
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class DriverViewSet(AgentViewSet):
    """Drivers (role DRIVER): same management as agents — one-time password, reset, block."""

    role = Role.DRIVER
