from django.urls import path
from rest_framework.routers import SimpleRouter

from .views import BonusRuleViewSet, ReportView, SimulateView

router = SimpleRouter()
router.register("bonuses/rules", BonusRuleViewSet, basename="bonus-rules")

urlpatterns = [
    path("bonuses/simulate/", SimulateView.as_view(), name="bonuses-simulate"),
    path("bonuses/report/", ReportView.as_view(), name="bonuses-report"),
    *router.urls,
]
