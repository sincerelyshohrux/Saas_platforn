from django.db.models import Count, Q
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema, inline_serializer
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.throttling import SimpleRateThrottle
from rest_framework.views import APIView

from apps.core.pagination import StandardPagination
from apps.core.permissions import IsSuperAdmin

from . import services
from .models import Lead, LeadStatus
from .serializers import (
    AdminLeadSerializer,
    LeadSubmitSerializer,
    LeadSummarySerializer,
    LeadUpdateSerializer,
)


class LeadIPThrottle(SimpleRateThrottle):
    """The form is public: a per-IP cap keeps a script from flooding the owner's inbox and Telegram."""

    scope = "lead_ip"

    def get_cache_key(self, request, view):
        return self.cache_format % {"scope": self.scope, "ident": self.get_ident(request)}


class LeadSubmitView(APIView):
    """Public trial request form (landing page). The answer never says whether the phone was known."""

    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [LeadIPThrottle]

    @extend_schema(
        request=LeadSubmitSerializer,
        responses={201: inline_serializer("LeadAccepted", {"ok": serializers.BooleanField()})},
    )
    def post(self, request):
        serializer = LeadSubmitSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        if not data.pop("website", ""):
            data = {key: value.strip() if isinstance(value, str) else value for key, value in data.items()}
            services.submit(data)
        return Response({"ok": True}, status=status.HTTP_201_CREATED)


STATUS_FILTERS = {*LeadStatus.values, "all"}


class AdminLeadViewSet(
    mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.UpdateModelMixin, viewsets.GenericViewSet
):
    """Owner inbox. Default filter: new leads, newest first."""

    permission_classes = [IsSuperAdmin]
    serializer_class = AdminLeadSerializer
    pagination_class = StandardPagination
    http_method_names = ["get", "patch", "head", "options"]

    def get_queryset(self):
        queryset = Lead.objects.select_related("handled_by")
        if self.action != "list":
            return queryset
        wanted = self.request.query_params.get("status", LeadStatus.NEW)
        if wanted not in STATUS_FILTERS:
            wanted = LeadStatus.NEW
        if wanted != "all":
            queryset = queryset.filter(status=wanted)
        search = self.request.query_params.get("search", "").strip()
        if search:
            digits = "".join(ch for ch in search if ch.isdigit())
            match = (
                Q(name__icontains=search)
                | Q(business_name__icontains=search)
                | Q(instagram_username__icontains=search.lstrip("@"))
            )
            if len(digits) >= 3:
                match |= Q(phone__contains=digits)
            queryset = queryset.filter(match)
        return queryset.order_by("-created_at")

    @extend_schema(
        parameters=[
            OpenApiParameter(
                "status", OpenApiTypes.STR, description="new (default), contacted, won, lost or all"
            ),
            OpenApiParameter("search", OpenApiTypes.STR, description="Name, business name or phone digits"),
        ]
    )
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    @extend_schema(request=LeadUpdateSerializer, responses={200: AdminLeadSerializer})
    def partial_update(self, request, *args, **kwargs):
        lead = self.get_object()
        serializer = LeadUpdateSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        lead = services.update(lead, serializer.validated_data, request.user, request)
        return Response(AdminLeadSerializer(lead).data)

    @extend_schema(responses={200: LeadSummarySerializer}, description="Lead counts per status")
    @action(detail=False, methods=["get"])
    def summary(self, request):
        counts = dict(Lead.objects.values("status").annotate(n=Count("id")).values_list("status", "n"))
        data = {value: counts.get(value, 0) for value in LeadStatus.values}
        data["all"] = sum(data.values())
        return Response(LeadSummarySerializer(data).data)
