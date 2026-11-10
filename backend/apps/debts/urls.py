from django.urls import path

from .views import AdvancesView, DebtorsView, DebtStatsView, ManualEntryView

urlpatterns = [
    path("debts/", DebtorsView.as_view(), name="debts-debtors"),
    path("debts/advances/", AdvancesView.as_view(), name="debts-advances"),
    path("debts/stats/", DebtStatsView.as_view(), name="debts-stats"),
    path("debts/entries/", ManualEntryView.as_view(), name="debts-entries"),
]
