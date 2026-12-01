from django.urls import path
from rest_framework.routers import SimpleRouter

from .views import AdminPostViewSet, InstagramStatusView, MediaView, WebhookView

router = SimpleRouter()
router.register("admin/instagram/posts", AdminPostViewSet, basename="admin-instagram-posts")

urlpatterns = [
    path("instagram/webhook/", WebhookView.as_view(), name="instagram-webhook"),
    path("instagram/media/<str:token>/", MediaView.as_view(), name="instagram-media"),
    path("admin/instagram/status/", InstagramStatusView.as_view(), name="admin-instagram-status"),
    *router.urls,
]
