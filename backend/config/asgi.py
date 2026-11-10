"""ASGI entrypoint. WebSocket routing (Channels) is added in the Telegram/realtime phase."""

import os

from django.core.asgi import get_asgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.prod")

application = get_asgi_application()
