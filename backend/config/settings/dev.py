from .base import *  # noqa: F403
from .base import ALLOWED_HOSTS, INSTALLED_APPS, REST_FRAMEWORK

DEBUG = True

REST_FRAMEWORK = {
    **REST_FRAMEWORK,
    "DEFAULT_RENDERER_CLASSES": [
        "rest_framework.renderers.JSONRenderer",
        "rest_framework.renderers.BrowsableAPIRenderer",
    ],
}

# Run Celery tasks inline so development works without a worker.
CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True

# Dev runs on plain http://localhost
REFRESH_COOKIE_SECURE = False

STATS_RECOMPUTE_ON_COMMIT = True

# Daphne first: `runserver` then serves HTTP and WebSockets (ASGI) from one process.
INSTALLED_APPS = ["daphne", *INSTALLED_APPS]

# The Telegram Mini App needs HTTPS: in development it is opened through an ngrok tunnel to Vite.
ALLOWED_HOSTS = [*ALLOWED_HOSTS, ".ngrok-free.app", ".ngrok-free.dev", ".ngrok.app"]
