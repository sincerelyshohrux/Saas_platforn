from django.urls import path

from . import views

urlpatterns = [
    path("analytics/summary/", views.SummaryView.as_view(), name="analytics-summary"),
    path("analytics/daily/", views.DailyView.as_view(), name="analytics-daily"),
    path("analytics/monthly/", views.MonthlyView.as_view(), name="analytics-monthly"),
    path("analytics/top-products/", views.TopProductsView.as_view(), name="analytics-top-products"),
    path("analytics/customers-top/", views.TopCustomersView.as_view(), name="analytics-top-customers"),
    path("analytics/sources/", views.SourcesView.as_view(), name="analytics-sources"),
    path("admin/overview/", views.OverviewView.as_view(), name="admin-overview"),
    path(
        "admin/shops/<uuid:pk>/overview/", views.AdminShopOverviewView.as_view(), name="admin-shop-overview"
    ),
    path("admin/subscriptions/expiring/", views.ExpiringView.as_view(), name="admin-expiring"),
    path("admin/audit-logs/", views.AuditLogView.as_view(), name="admin-audit-logs"),
]
