from django.urls import path

from .mobile_views import (
    MobileDeviceListView,
    MobileDeviceRevokeView,
    MobileLoginView,
    MobileLogoutView,
    MobileRefreshView,
)
from .views import ChangePasswordView, LoginView, LogoutView, MeView, RefreshView

urlpatterns = [
    path("auth/login/", LoginView.as_view(), name="auth-login"),
    path("auth/refresh/", RefreshView.as_view(), name="auth-refresh"),
    path("auth/logout/", LogoutView.as_view(), name="auth-logout"),
    path("auth/me/", MeView.as_view(), name="auth-me"),
    path("auth/change-password/", ChangePasswordView.as_view(), name="auth-change-password"),
    path("auth/mobile/login/", MobileLoginView.as_view(), name="auth-mobile-login"),
    path("auth/mobile/refresh/", MobileRefreshView.as_view(), name="auth-mobile-refresh"),
    path("auth/mobile/logout/", MobileLogoutView.as_view(), name="auth-mobile-logout"),
    path("auth/devices/", MobileDeviceListView.as_view(), name="auth-devices"),
    path("auth/devices/<uuid:pk>/", MobileDeviceRevokeView.as_view(), name="auth-device-revoke"),
]
