from django.urls import path
from rest_framework.routers import SimpleRouter

from .views import AdminLeadViewSet, LeadSubmitView

router = SimpleRouter()
router.register("admin/leads", AdminLeadViewSet, basename="admin-leads")

urlpatterns = [path("leads/", LeadSubmitView.as_view(), name="lead-submit"), *router.urls]
