from django.urls import path
from rest_framework.routers import SimpleRouter

from . import views

router = SimpleRouter()
router.register("tma/orders", views.TmaOrderViewSet, basename="tma-orders")

urlpatterns = [
    path("telegram/webhook/<str:secret>/", views.WebhookView.as_view(), name="telegram-webhook"),
    path("telegram/link/", views.TelegramLinkView.as_view(), name="telegram-link"),
    path("telegram/shop-switch/", views.ShopTelegramSwitchView.as_view(), name="telegram-shop-switch"),
    path("admin/telegram/", views.AdminTelegramView.as_view(), name="admin-telegram"),
    path(
        "customers/<uuid:pk>/telegram-invite/",
        views.CustomerInviteView.as_view(),
        name="customer-telegram-invite",
    ),
    path("customers/<uuid:pk>/telegram/", views.CustomerTelegramView.as_view(), name="customer-telegram"),
    path("tma/auth/", views.TmaAuthView.as_view(), name="tma-auth"),
    path("tma/refresh/", views.TmaRefreshView.as_view(), name="tma-refresh"),
    path("tma/me/", views.TmaMeView.as_view(), name="tma-me"),
    path("tma/categories/", views.TmaCategoryListView.as_view(), name="tma-categories"),
    path("tma/products/", views.TmaProductListView.as_view(), name="tma-products"),
    path("tma/cart/preview/", views.TmaPreviewView.as_view(), name="tma-preview"),
    *router.urls,
]
