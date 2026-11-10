from django.urls import path
from rest_framework.routers import SimpleRouter

from .views import CustomerMapView, CustomerViewSet

router = SimpleRouter()
router.register("customers", CustomerViewSet, basename="customers")

urlpatterns = [
    path("map/customers/", CustomerMapView.as_view(), name="map-customers"),
    *router.urls,
]
