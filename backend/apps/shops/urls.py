from django.urls import path
from rest_framework.routers import SimpleRouter

from .views import AdminShopViewSet, PricingView, SubscriptionPaymentViewSet

router = SimpleRouter()
router.register("shops", AdminShopViewSet, basename="admin-shops")
router.register("subscription-payments", SubscriptionPaymentViewSet, basename="admin-subscription-payments")

urlpatterns = [path("pricing/", PricingView.as_view(), name="admin-pricing"), *router.urls]
