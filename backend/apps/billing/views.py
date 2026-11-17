from django.http import FileResponse
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, OpenApiResponse, extend_schema
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.core.errors import BusinessError
from apps.core.pagination import StandardPagination
from apps.core.permissions import IsShopAdmin, IsSuperAdmin
from apps.core.storage import private_storage
from apps.shops.models import PlatformPricing

from . import services
from .models import PaymentRequest, RequestStatus
from .serializers import (
    AdminPaymentRequestSerializer,
    BillingStateSerializer,
    CreateRequestSerializer,
    PaymentRequestSerializer,
    ReceiptSerializer,
    RejectSerializer,
)


def _receipt_response(item: PaymentRequest) -> FileResponse:
    if not item.receipt or not private_storage.exists(item.receipt):
        raise BusinessError("not_found", "Chek topilmadi.", status_code=404)
    extension = "pdf" if item.receipt_type == "application/pdf" else "webp"
    response = FileResponse(
        private_storage.open(item.receipt, "rb"),
        content_type=item.receipt_type,
        filename=f"{item.reference}.{extension}",
        as_attachment=True,
    )
    # A PDF is stored as uploaded: if a browser renders it anyway, give it no script/same-origin powers.
    response["Content-Security-Policy"] = "sandbox; default-src 'none'"
    response["Cache-Control"] = "private, no-store"
    response["X-Content-Type-Options"] = "nosniff"
    return response


class ShopBillingView(APIView):
    """Shop admin: payment details, the open invoice and recent invoices. Works with an expired plan."""

    permission_classes = [IsShopAdmin]
    allow_subscription_expired = True

    @extend_schema(responses={200: BillingStateSerializer})
    def get(self, request):
        shop = request.user.shop
        enabled = services.payments_enabled()
        data = {
            "enabled": enabled,
            "details": PlatformPricing.current() if enabled else None,
            "open": services.open_request(shop),
            "history": PaymentRequest.objects.filter(shop=shop).exclude(status__in=services.OPEN_STATUSES)[
                :10
            ],
        }
        return Response(BillingStateSerializer(data).data)


class ShopPaymentRequestViewSet(viewsets.GenericViewSet):
    permission_classes = [IsShopAdmin]
    allow_subscription_expired = True
    serializer_class = PaymentRequestSerializer

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return PaymentRequest.objects.none()
        return PaymentRequest.objects.filter(shop_id=self.request.user.shop_id)

    @extend_schema(request=CreateRequestSerializer, responses={201: PaymentRequestSerializer})
    def create(self, request):
        serializer = CreateRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        item = services.create_request(
            request.user.shop, serializer.validated_data["period"], request.user, request
        )
        return Response(PaymentRequestSerializer(item).data, status=status.HTTP_201_CREATED)

    @extend_schema(
        request={"multipart/form-data": ReceiptSerializer}, responses={200: PaymentRequestSerializer}
    )
    @action(detail=True, methods=["post"], parser_classes=[MultiPartParser, FormParser])
    def receipt(self, request, pk=None):
        serializer = ReceiptSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        item = services.submit_receipt(
            request.user.shop,
            pk,
            serializer.validated_data["file"],
            serializer.validated_data.get("note", ""),
            request.user,
            request,
        )
        return Response(PaymentRequestSerializer(item).data)

    @extend_schema(request=None, responses={200: PaymentRequestSerializer})
    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        item = services.cancel_request(request.user.shop, pk, request.user, request)
        return Response(PaymentRequestSerializer(item).data)


class AdminPaymentRequestViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Super admin review queue. Default filter: receipts waiting for review."""

    permission_classes = [IsSuperAdmin]
    serializer_class = AdminPaymentRequestSerializer
    pagination_class = StandardPagination

    def get_queryset(self):
        queryset = PaymentRequest.objects.select_related("shop", "reviewed_by")
        if self.action != "list":
            return queryset
        wanted = self.request.query_params.get("status", RequestStatus.SUBMITTED)
        if wanted == "all":
            return queryset.order_by("-created_at")
        # Oldest receipt first: the review queue is first come, first served.
        return queryset.filter(status=wanted).order_by("submitted_at", "created_at")

    @extend_schema(
        parameters=[OpenApiParameter("status", OpenApiTypes.STR, description="submitted (default) or all")]
    )
    def list(self, request, *args, **kwargs):
        return super().list(request, *args, **kwargs)

    @extend_schema(responses={200: OpenApiResponse(description="Receipt file (image/webp or PDF)")})
    @action(detail=True, methods=["get"])
    def file(self, request, pk=None):
        return _receipt_response(self.get_object())

    @extend_schema(request=None, responses={200: AdminPaymentRequestSerializer})
    @action(detail=True, methods=["post"])
    def approve(self, request, pk=None):
        self.get_object()
        item = services.approve(pk, request.user, request)
        return Response(AdminPaymentRequestSerializer(item).data)

    @extend_schema(request=RejectSerializer, responses={200: AdminPaymentRequestSerializer})
    @action(detail=True, methods=["post"])
    def reject(self, request, pk=None):
        self.get_object()
        serializer = RejectSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        item = services.reject(pk, serializer.validated_data["reason"], request.user, request)
        return Response(AdminPaymentRequestSerializer(item).data)
