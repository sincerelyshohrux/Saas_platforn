from django.urls import path

from .views import AppVersionView, HealthView

urlpatterns = [
    path("health/", HealthView.as_view(), name="health"),
    path("app/version/", AppVersionView.as_view(), name="app-version"),
]
