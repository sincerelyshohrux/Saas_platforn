from django.urls import path
from rest_framework.routers import SimpleRouter

from . import views

router = SimpleRouter()
router.register("agents", views.AgentViewSet, basename="agents")
router.register("drivers", views.DriverViewSet, basename="drivers")

# Fixed routes come BEFORE the router so they are never treated as an agent id.
urlpatterns = [
    path("agents/location/", views.LocationPingView.as_view(), name="agents-location"),
    path("agents/stats/", views.AgentStatsView.as_view(), name="agents-stats"),
    path("agents/active/", views.ActiveAgentsView.as_view(), name="agents-active"),
    path("agents/live-locations/", views.LiveLocationsView.as_view(), name="agents-live"),
    *router.urls,
]
