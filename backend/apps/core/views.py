from django.conf import settings
from django.core.cache import cache
from django.db import connection
from drf_spectacular.utils import extend_schema
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView


class HealthView(APIView):
    authentication_classes: list = []
    permission_classes = [AllowAny]
    throttle_classes: list = []  # polled by Docker and uptime monitors

    @extend_schema(responses={200: dict, 503: dict})
    def get(self, request):
        db_ok = cache_ok = False
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT 1")
                db_ok = cursor.fetchone() == (1,)
        except Exception:  # noqa: BLE001 - health check reports, never raises
            db_ok = False
        try:
            cache.set("health:ping", "1", 5)
            cache_ok = cache.get("health:ping") == "1"
        except Exception:  # noqa: BLE001
            cache_ok = False
        ok = db_ok and cache_ok
        return Response(
            {"status": "ok" if ok else "degraded", "db": db_ok, "cache": cache_ok}, status=200 if ok else 503
        )


class AppVersionView(APIView):
    """Mobile app update policy: versions below `min_supported` must update before use."""

    authentication_classes: list = []
    permission_classes = [AllowAny]

    @extend_schema(responses={200: dict})
    def get(self, request):
        return Response(
            {
                "min_supported": settings.MOBILE_MIN_VERSION,
                "latest": settings.MOBILE_LATEST_VERSION,
                "store_url": {
                    "ios": settings.MOBILE_STORE_URL_IOS,
                    "android": settings.MOBILE_STORE_URL_ANDROID,
                },
            }
        )
