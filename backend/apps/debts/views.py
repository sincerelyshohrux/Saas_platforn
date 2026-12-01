from django.utils import timezone
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import generics, serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.idempotency import idempotent
from apps.core.money import m2
from apps.core.permissions import IsShopAdmin
from apps.core.search import SearchFilter

from . import services
from .serializers import DebtorSerializer, DebtStatsSerializer, ManualEntrySerializer

EntryResponse = inline_serializer(
    "DebtEntryResponse",
    {
        "customer_id": serializers.UUIDField(),
        "balance": serializers.CharField(),
        "entry_id": serializers.UUIDField(),
    },
)


class DebtorsView(generics.ListAPIView):
    """Customers who owe money, largest debt first, with the last payment date.

    `?overdue=true`: only debts past their due date, the most overdue first."""

    permission_classes = [IsShopAdmin]
    serializer_class = DebtorSerializer
    filter_backends = [SearchFilter]
    search_fields = ["name", "phone"]

    def get_queryset(self):
        queryset = services.debtor_queryset(self.request.user.shop_id).filter(balance__gt=0)
        if self.request.query_params.get("overdue") == "true":
            return queryset.filter(debt_due_date__lt=timezone.localdate()).order_by("debt_due_date", "name")
        return queryset.order_by("-balance", "name")


class AdvancesView(DebtorsView):
    """Customers with an advance (the shop owes them), largest first."""

    def get_queryset(self):
        return (
            services.debtor_queryset(self.request.user.shop_id)
            .filter(balance__lt=0)
            .order_by("balance", "name")
        )


class DebtStatsView(APIView):
    permission_classes = [IsShopAdmin]

    @extend_schema(responses={200: DebtStatsSerializer})
    def get(self, request):
        return Response(DebtStatsSerializer(services.debt_stats(request.user.shop_id)).data)


class ManualEntryView(APIView):
    permission_classes = [IsShopAdmin]

    @extend_schema(request=ManualEntrySerializer, responses={201: EntryResponse})
    @idempotent
    def post(self, request):
        serializer = ManualEntrySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        customer, entry = services.record_manual_entry(
            request.user,
            data["customer_id"],
            data["type"],
            data["amount"],
            data.get("note", ""),
            request=request,
        )
        return Response(
            {"customer_id": str(customer.id), "balance": m2(customer.balance), "entry_id": str(entry.id)},
            status=status.HTTP_201_CREATED,
        )
