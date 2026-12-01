from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from apps.shops.views import ShopSettingsView, ShopSubscriptionView

api_v1 = [
    path("", include("apps.core.urls")),
    path("", include("apps.accounts.urls")),
    path("admin/", include("apps.shops.urls")),
    path("shop/settings/", ShopSettingsView.as_view(), name="shop-settings"),
    path("shop/subscription/", ShopSubscriptionView.as_view(), name="shop-subscription"),
    path("", include("apps.catalog.urls")),
    path("", include("apps.inventory.urls")),
    path("", include("apps.customers.urls")),
    path("", include("apps.debts.urls")),
    path("", include("apps.bonuses.urls")),
    path("", include("apps.orders.urls")),
    path("", include("apps.analytics.urls")),
    path("", include("apps.agents.urls")),
    path("", include("apps.delivery.urls")),
    path("", include("apps.telegram_bot.urls")),
    path("", include("apps.billing.urls")),
    path("", include("apps.assistant.urls")),
    path("", include("apps.leads.urls")),
    path("", include("apps.instagram.urls")),
]

urlpatterns = [
    path("api/v1/", include(api_v1)),
]

if settings.DEBUG:
    urlpatterns += [
        path("django-admin/", admin.site.urls),
        path("api/v1/schema/", SpectacularAPIView.as_view(permission_classes=[]), name="schema"),
        path(
            "api/v1/docs/",
            SpectacularSwaggerView.as_view(url_name="schema", permission_classes=[]),
            name="docs",
        ),
    ]
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
