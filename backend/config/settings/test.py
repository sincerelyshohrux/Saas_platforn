from .base import *  # noqa: F403
from .base import DATABASES

DEBUG = False

# Tests run on PostgreSQL (never SQLite): concurrency guarantees depend on it.
DATABASES["default"]["CONN_MAX_AGE"] = 0
DATABASES["default"]["TEST"] = {"NAME": "test_saas_platf"}

CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}

PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]

CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True

REFRESH_COOKIE_SECURE = False

LOGGING = {"version": 1, "disable_existing_loggers": False}

# Tests call the pipeline explicitly (and one test enables this with override).
STATS_RECOMPUTE_ON_COMMIT = False

CHANNEL_LAYERS = {"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}}

# Tests never use the developer's real bot (.env); outgoing calls are captured by a conftest fixture.
TELEGRAM_BOT_TOKEN = "123456:TEST-TOKEN"
TELEGRAM_BOT_USERNAME = "KarvonTestBot"
TELEGRAM_WEBHOOK_SECRET = "test-webhook-secret"
TELEGRAM_MINIAPP_URL = "https://miniapp.test/tma.html"

# Tests never reach a real model (.env may point at the developer's local Ollama or a Claude key).
ASSISTANT_PROVIDER = "none"
ASSISTANT_API_KEY = ""

# Tests never reach the real Instagram account; outgoing calls are captured by a fixture.
INSTAGRAM_ACCOUNT_ID = ""
INSTAGRAM_APP_SECRET = ""
INSTAGRAM_ACCESS_TOKEN = ""
INSTAGRAM_VERIFY_TOKEN = ""
INSTAGRAM_KEYWORDS = "BOT,CRM,NASIYA,KARVON,SAYT"
PUBLIC_SITE_URL = "https://karvon.test"
