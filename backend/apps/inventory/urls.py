from django.urls import path
from rest_framework.routers import SimpleRouter

from .views import StockAddView, StockAdjustView, StockMovementViewSet

router = SimpleRouter()
router.register("stock/movements", StockMovementViewSet, basename="stock-movements")

urlpatterns = [
    path("stock/add/", StockAddView.as_view(), name="stock-add"),
    path("stock/adjust/", StockAdjustView.as_view(), name="stock-adjust"),
    *router.urls,
]
