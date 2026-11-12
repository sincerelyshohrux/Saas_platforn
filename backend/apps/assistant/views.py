from drf_spectacular.utils import extend_schema
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from apps.core.errors import BusinessError
from apps.core.permissions import IsShopAdmin

from . import tools
from .providers import get_provider
from .serializers import (
    AskResponseSerializer,
    AskSerializer,
    AssistantStateSerializer,
    CustomerLookupSerializer,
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
    """Free-text question. Until an LLM provider is configured this answers 503 assistant_not_configured."""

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
        answer = provider.answer(
            shop_id=request.user.shop_id,
            question=serializer.validated_data["question"],
            language=getattr(request.user, "language", "uz") or "uz",
        )
        return Response({"answer": answer})
