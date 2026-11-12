from django.urls import path
from rest_framework.routers import SimpleRouter

from . import views

shop_router = SimpleRouter()
shop_router.register(
    "shop/billing/requests", views.ShopPaymentRequestViewSet, basename="shop-payment-requests"
)
admin_router = SimpleRouter()
admin_router.register(
    "admin/payment-requests", views.AdminPaymentRequestViewSet, basename="admin-payment-requests"
)

urlpatterns = [
    path("shop/billing/", views.ShopBillingView.as_view(), name="shop-billing"),
    *shop_router.urls,
    *admin_router.urls,
]
