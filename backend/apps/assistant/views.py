from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.core.errors import BusinessError
from apps.core.permissions import IsShopAdmin, IsShopStaff
from apps.core.roles import Role

from . import order_draft, tools
from .providers import ProviderError, get_provider
from .serializers import (
    AskResponseSerializer,
    AskSerializer,
    AssistantStateSerializer,
    CustomerLookupSerializer,
    OrderDraftRequestSerializer,
    OrderDraftStateSerializer,
    QuickRequestSerializer,
    QuickResponseSerializer,
)


class AssistantStateView(APIView):
    permission_classes = [IsShopAdmin]

    @extend_schema(responses={200: AssistantStateSerializer})
    def get(self, request):
        data = {"configured": get_provider() is not None, "intents": list(tools.QUICK_INTENTS)}
        return Response(AssistantStateSerializer(data).data)


class AssistantQuickView(APIView):
    """A ready-made question: one read-only tool over the caller's own shop. Works without an LLM."""

    permission_classes = [IsShopAdmin]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "burst"

    @extend_schema(request=QuickRequestSerializer, responses={200: QuickResponseSerializer})
    def post(self, request):
        serializer = QuickRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        intent = serializer.validated_data["intent"]
        data = tools.run_tool(request.user.shop_id, intent)
        return Response({"intent": intent, "data": data})


class AssistantCustomerView(APIView):
    permission_classes = [IsShopAdmin]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "burst"

    @extend_schema(request=CustomerLookupSerializer, responses={200: QuickResponseSerializer})
    def post(self, request):
        serializer = CustomerLookupSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = tools.run_tool(request.user.shop_id, "customer_balance", serializer.validated_data)
        return Response({"intent": "customer_balance", "data": data})


class AssistantAskView(APIView):
    """Free-text question answered by an LLM over read-only shop tools; 503 without a provider."""

    permission_classes = [IsShopAdmin]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "assistant"

    @extend_schema(request=AskSerializer, responses={200: AskResponseSerializer})
    def post(self, request):
        serializer = AskSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        provider = get_provider()
        if provider is None:
            raise BusinessError(
                "assistant_not_configured",
                "AI yordamchi hali ulanmagan: hozircha tayyor savollardan foydalaning.",
                status_code=503,
            )
        try:
            answer = provider.answer(
                shop_id=request.user.shop_id,
                question=serializer.validated_data["question"],
                language=getattr(request.user, "language", "uz") or "uz",
                history=serializer.validated_data.get("history", []),
            )
        except ProviderError as exc:
            raise BusinessError(
                "assistant_unavailable",
                "AI yordamchi hozir javob bera olmadi. Birozdan keyin qayta urinib ko'ring.",
                status_code=503,
            ) from exc
        return Response({"answer": answer})


def _not_configured() -> BusinessError:
    return BusinessError(
        "assistant_not_configured",
        "AI yordamchi hali ulanmagan: hozircha tayyor savollardan foydalaning.",
        status_code=503,
    )


def _unavailable() -> BusinessError:
    return BusinessError(
        "assistant_unavailable",
        "AI yordamchi hozir javob bera olmadi. Birozdan keyin qayta urinib ko'ring.",
        status_code=503,
    )


class AssistantOrderDraftView(APIView):
    """A sentence → customer, products and payment matched in this shop. Read-only: nothing is created."""

    permission_classes = [IsShopStaff]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "assistant"

    def get_throttles(self):
        # Asking whether the feature is on costs nothing; only parsing is limited.
        return super().get_throttles() if self.request.method == "POST" else []

    @extend_schema(responses={200: OrderDraftStateSerializer})
    def get(self, request):
        return Response({"configured": get_provider() is not None})

    @extend_schema(request=OrderDraftRequestSerializer, responses={200: OpenApiTypes.OBJECT})
    def post(self, request):
        serializer = OrderDraftRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        provider = get_provider()
        if provider is None:
            raise _not_configured()
        try:
            parsed = provider.extract(
                system=order_draft.SYSTEM_PROMPT,
                text=serializer.validated_data["text"],
                schema=order_draft.SCHEMA,
            )
        except ProviderError as exc:
            raise _unavailable() from exc
        return Response(
            order_draft.resolve(
                request.user.shop_id, parsed, show_balance=request.user.role == Role.SHOP_ADMIN
            )
        )
