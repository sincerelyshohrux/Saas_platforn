from django.urls import path
from rest_framework.routers import SimpleRouter

from . import views

router = SimpleRouter()
router.register("vehicles", views.VehicleViewSet, basename="vehicles")
router.register("delivery/trips", views.TripViewSet, basename="delivery-trips")
router.register("driver/trips", views.DriverTripViewSet, basename="driver-trips")

urlpatterns = [
    path("delivery/queue/", views.QueueView.as_view(), name="delivery-queue"),
    path("delivery/live/", views.LiveView.as_view(), name="delivery-live"),
    path("delivery/report/", views.ReportView.as_view(), name="delivery-report"),
    path("driver/stops/<uuid:stop_id>/arrive/", views.ArriveView.as_view(), name="driver-stop-arrive"),
    path("driver/stops/<uuid:stop_id>/deliver/", views.DeliverView.as_view(), name="driver-stop-deliver"),
    path("driver/stops/<uuid:stop_id>/fail/", views.FailView.as_view(), name="driver-stop-fail"),
    path(
        "driver/stops/<uuid:stop_id>/set-location/",
        views.SetLocationView.as_view(),
        name="driver-stop-location",
    ),
    path("driver/location/", views.DriverLocationView.as_view(), name="driver-location"),
    *router.urls,
]
