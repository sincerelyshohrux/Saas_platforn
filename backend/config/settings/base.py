"""Base settings shared by every environment."""

import os
from datetime import timedelta
from pathlib import Path

from celery.schedules import crontab
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent.parent
load_dotenv(BASE_DIR / ".env")


def env(name: str, default: str | None = None) -> str:
    value = os.environ.get(name, default)
    if value is None:
        raise RuntimeError(f"Environment variable {name} is required")
    return value


def env_list(name: str, default: str = "") -> list[str]:
    return [item.strip() for item in env(name, default).split(",") if item.strip()]


def env_bool(name: str, default: bool = False) -> bool:
    return env(name, "1" if default else "0").lower() in {"1", "true", "yes", "on"}


SECRET_KEY = env("SECRET_KEY", "dev-insecure-secret-key-change-me-0123456789-abcdefghijklmnopqrstuvwxyz")
JWT_SIGNING_KEY = env("JWT_SIGNING_KEY", "dev-insecure-jwt-signing-key-change-me-0123456789")
DEBUG = False
ALLOWED_HOSTS = env_list("ALLOWED_HOSTS", "localhost,127.0.0.1")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.postgres",
    # third party
    "rest_framework",
    "rest_framework_simplejwt.token_blacklist",
    "django_filters",
    "corsheaders",
    "drf_spectacular",
    "channels",
    # local
    "apps.core",
    "apps.shops",
    "apps.accounts",
    "apps.audit",
    "apps.catalog",
    "apps.inventory",
    "apps.customers",
    "apps.debts",
    "apps.bonuses",
    "apps.orders",
    "apps.analytics",
    "apps.agents",
    "apps.delivery",
    "apps.realtime",
    "apps.telegram_bot",
    "apps.billing",
    "apps.assistant",
    "apps.leads",
    "apps.instagram",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": env("POSTGRES_DB", "saas_platf"),
        "USER": env("POSTGRES_USER", ""),
        "PASSWORD": env("POSTGRES_PASSWORD", ""),
        "HOST": env("POSTGRES_HOST", "localhost"),
        "PORT": env("POSTGRES_PORT", "5432"),
        "CONN_MAX_AGE": int(env("DB_CONN_MAX_AGE", "60")),
        "CONN_HEALTH_CHECKS": True,
        "ATOMIC_REQUESTS": False,
    }
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
AUTH_USER_MODEL = "accounts.User"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 10}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
    {"NAME": "apps.accounts.validators.StrongPasswordValidator"},
]

LANGUAGE_CODE = "uz"
LANGUAGES = [("uz", "O'zbekcha"), ("ru", "Русский"), ("en", "English")]
TIME_ZONE = "Asia/Tashkent"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "media/"
MEDIA_ROOT = Path(env("MEDIA_ROOT", str(BASE_DIR / "media")))  # public: product images only
# Receipts and import files: never served by the web server, only streamed by permission-checked views.
PRIVATE_MEDIA_ROOT = Path(env("PRIVATE_MEDIA_ROOT", str(BASE_DIR / "private_media")))

REDIS_URL = env("REDIS_URL", "redis://localhost:6379/0")
CACHES = {
    "default": {
        "BACKEND": "django_redis.cache.RedisCache",
        "LOCATION": REDIS_URL,
        "OPTIONS": {"CLIENT_CLASS": "django_redis.client.DefaultClient"},
        "KEY_PREFIX": "saas",
    }
}

# Uploads
DATA_UPLOAD_MAX_MEMORY_SIZE = 2 * 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 2 * 1024 * 1024
IMPORT_MAX_BYTES = 10 * 1024 * 1024
IMPORT_MAX_ROWS = 100_000
IMPORT_MAX_ERRORS_STORED = 10_000
IMAGE_MAX_BYTES = 5 * 1024 * 1024
IMAGE_MAX_SIDE = 6000

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["apps.core.authentication.TenantJWTAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["apps.core.permissions.IsActiveAccount"],
    "DEFAULT_PAGINATION_CLASS": "apps.core.pagination.StandardPagination",
    "PAGE_SIZE": 25,
    "DEFAULT_FILTER_BACKENDS": [
        "django_filters.rest_framework.DjangoFilterBackend",
        "apps.core.search.SearchFilter",
        "rest_framework.filters.OrderingFilter",
    ],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": [
        "rest_framework.parsers.JSONParser",
        "rest_framework.parsers.MultiPartParser",
    ],
    "EXCEPTION_HANDLER": "apps.core.exceptions.api_exception_handler",
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "COERCE_DECIMAL_TO_STRING": True,
    # Applied to every view (views with their own throttle_classes replace these). Anonymous requests are
    # not counted here: the only public endpoints (login, Mini App auth, webhook) have their own limits.
    "DEFAULT_THROTTLE_CLASSES": [
        "apps.core.throttles.UserBurstThrottle",
        "apps.core.throttles.UserSustainedThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {
        "user_burst": env("THROTTLE_USER_BURST", "300/min"),
        "user_sustained": env("THROTTLE_USER_SUSTAINED", "6000/hour"),
        "login_ip": "20/min",
        # Public trial request form (landing page): per IP.
        "lead_ip": env("THROTTLE_LEAD_IP", "10/hour"),
        "tma_auth": "30/min",
        # Many agents can share one shop Wi-Fi IP; each refreshes about every 15 minutes.
        "mobile_refresh": "120/min",
        "burst": "120/min",
        "assistant": "20/min",
    },
    "NUM_PROXIES": int(env("NUM_PROXIES", "0")),
    "TEST_REQUEST_DEFAULT_FORMAT": "json",
}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=15),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=7),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "UPDATE_LAST_LOGIN": False,
    "ALGORITHM": "HS256",
    "SIGNING_KEY": JWT_SIGNING_KEY,
    "AUTH_HEADER_TYPES": ("Bearer",),
    "USER_ID_FIELD": "id",
    "USER_ID_CLAIM": "user_id",
}

# Mobile app (docs/MOBILE_PLAN.md): refresh tokens bound to a device, JSON instead of a cookie.
MOBILE_REFRESH_TOKEN_LIFETIME = timedelta(days=30)
MOBILE_IDLE_TIMEOUT = timedelta(days=14)  # a device not refreshed for this long must sign in again
# Versions below MOBILE_MIN_VERSION must update before they can be used.
MOBILE_MIN_VERSION = env("MOBILE_MIN_VERSION", "1.0.0")
MOBILE_LATEST_VERSION = env("MOBILE_LATEST_VERSION", "1.0.0")
MOBILE_STORE_URL_IOS = env("MOBILE_STORE_URL_IOS", "")
MOBILE_STORE_URL_ANDROID = env("MOBILE_STORE_URL_ANDROID", "")

# Refresh token cookie (dashboard). TMA tokens are returned in JSON instead.
REFRESH_COOKIE_NAME = "refresh_token"
REFRESH_COOKIE_PATH = "/api/v1/auth/"
REFRESH_COOKIE_SECURE = True
REFRESH_COOKIE_SAMESITE = "Strict"

SPECTACULAR_SETTINGS = {
    "TITLE": "Karvon API",
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "COMPONENT_SPLIT_REQUEST": True,
    "ENUM_NAME_OVERRIDES": {
        "OrderStatusEnum": "apps.orders.models.OrderStatus",
        "OrderStatusChangeEnum": ["confirmed", "delivered", "cancelled"],
        "VehicleKindEnum": "apps.delivery.models.VehicleKind",
        "TripStatusEnum": "apps.delivery.models.TripStatus",
        "StopStatusEnum": "apps.delivery.models.StopStatus",
        "FailureReasonEnum": "apps.delivery.models.FailureReason",
        "PaymentRequestStatusEnum": "apps.billing.models.RequestStatus",
        "LeadStatusEnum": "apps.leads.models.LeadStatus",
        "LeadSourceEnum": "apps.leads.models.LeadSource",
        "OrderSourceEnum": "apps.orders.models.OrderSource",
        "AssistantIntentEnum": "apps.assistant.tools.QUICK_INTENTS",
    },
}

CORS_ALLOWED_ORIGINS = env_list("CORS_ALLOWED_ORIGINS", "http://localhost:5173")
CORS_ALLOW_CREDENTIALS = True
CORS_ALLOW_HEADERS = [
    "accept",
    "authorization",
    "content-type",
    "idempotency-key",
    "x-requested-with",
]
CSRF_TRUSTED_ORIGINS = env_list("CSRF_TRUSTED_ORIGINS", "http://localhost:5173")

# Celery
CELERY_BROKER_URL = env("CELERY_BROKER_URL", "redis://localhost:6379/1")
CELERY_RESULT_BACKEND = None
CELERY_TASK_ALWAYS_EAGER = False
CELERY_TASK_ACKS_LATE = True
CELERY_WORKER_PREFETCH_MULTIPLIER = 1
CELERY_TIMEZONE = TIME_ZONE
CELERY_BEAT_SCHEDULE = {
    "purge-idempotency-records": {
        "task": "apps.core.tasks.purge_idempotency_records",
        "schedule": 60 * 60,
    },
    "process-stats-dirty-days": {
        "task": "apps.analytics.tasks.process_dirty_days",
        "schedule": 60,
    },
    "maintain-location-partitions": {
        "task": "apps.agents.tasks.maintain_partitions",
        "schedule": crontab(hour=2, minute=30),
    },
    "recompute-recent-stats": {
        "task": "apps.analytics.tasks.recompute_recent_days",
        "schedule": crontab(hour=3, minute=15),
    },
    "telegram-subscription-reminders": {
        "task": "apps.telegram_bot.tasks.subscription_reminders",
        "schedule": crontab(hour=9, minute=0),
    },
    "telegram-debt-reminders": {
        "task": "apps.telegram_bot.tasks.debt_reminders",
        "schedule": crontab(hour=10, minute=0),
    },
    "telegram-daily-reports": {
        "task": "apps.telegram_bot.tasks.daily_reports",
        "schedule": crontab(hour=20, minute=0),
    },
    "instagram-weekly-report": {
        "task": "apps.instagram.tasks.weekly_report",
        "schedule": crontab(hour=9, minute=0, day_of_week=1),
    },
    "instagram-publish-posts": {
        "task": "apps.instagram.tasks.publish_posts",
        "schedule": 120,
    },
    "instagram-refresh-token": {
        "task": "apps.instagram.tasks.refresh_token",
        "schedule": crontab(hour=4, minute=0, day_of_week=0),
    },
}
# Recompute statistics right after an order commits (dev/test, eager Celery). Production relies on beat.
STATS_RECOMPUTE_ON_COMMIT = env("STATS_RECOMPUTE_ON_COMMIT", "0") == "1"

# Business constants
SHOP_TRIAL_DAYS = 30  # free trial for a new shop (one month)
LOGIN_LOCKOUT_MAX_FAILURES = 5
LOGIN_LOCKOUT_WINDOW_SECONDS = 15 * 60
LOGIN_LOCKOUT_SECONDS = 15 * 60
LOGIN_USERNAME_ALERT_THRESHOLD = 50
LOGIN_USERNAME_SLOWDOWN_THRESHOLD = 20
LOGIN_USERNAME_SLOWDOWN_SECONDS = 30
LOGIN_KNOWN_IP_SECONDS = 30 * 24 * 3600
IDEMPOTENCY_TTL_HOURS = 24
IDEMPOTENCY_STALE_SECONDS = 120

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"plain": {"format": "%(asctime)s %(levelname)s %(name)s %(message)s"}},
    "handlers": {"console": {"class": "logging.StreamHandler", "formatter": "plain"}},
    "root": {"handlers": ["console"], "level": "INFO"},
    "loggers": {"django.request": {"level": "WARNING"}},
}

# Channels (dashboard WebSocket). Redis in dev/prod; tests use the in-memory layer.
CHANNEL_LAYERS = {
    "default": {
        "BACKEND": "channels_redis.core.RedisChannelLayer",
        "CONFIG": {
            # redis-py 8 defaults socket_timeout to 5 s, the same as channels_redis' blocking-read window
            # (BZPOPMIN 5 s): idle sockets then die with 1011. Give reads clear headroom.
            "hosts": [{"address": REDIS_URL, "socket_timeout": 15}],
            "capacity": 1000,
            "expiry": 30,
        },
    }
}

# Telegram bot + Mini App (Phase 9). The token is a secret: only in .env, never logged.
TELEGRAM_BOT_TOKEN = env("TELEGRAM_BOT_TOKEN", "")
TELEGRAM_BOT_USERNAME = env("TELEGRAM_BOT_USERNAME", "").lstrip("@")
TELEGRAM_WEBHOOK_SECRET = env("TELEGRAM_WEBHOOK_SECRET", "")
# Public HTTPS address of the Mini App page (tma.html); empty = no "open shop" button yet.
TELEGRAM_MINIAPP_URL = env("TELEGRAM_MINIAPP_URL", "")
TELEGRAM_INITDATA_MAX_AGE = 3600
TELEGRAM_LINK_TTL_MINUTES = 15
TELEGRAM_INVITE_TTL_DAYS = 7

# Instagram automation for the platform's own account (Instagram API with Instagram Login).
# Everything stays off until the account id, app secret and token are set. See docs/INSTAGRAM.md.
INSTAGRAM_ACCOUNT_ID = env("INSTAGRAM_ACCOUNT_ID", "")
INSTAGRAM_APP_SECRET = env("INSTAGRAM_APP_SECRET", "")
INSTAGRAM_ACCESS_TOKEN = env("INSTAGRAM_ACCESS_TOKEN", "")
INSTAGRAM_VERIFY_TOKEN = env("INSTAGRAM_VERIFY_TOKEN", "")
INSTAGRAM_API_VERSION = env("INSTAGRAM_API_VERSION", "v24.0")
# Comment words that start the automation (whole word, any case).
INSTAGRAM_KEYWORDS = env("INSTAGRAM_KEYWORDS", "BOT,CRM,NASIYA,KARVON,SAYT")
# Scheduled Reels: upload cap (Caddy allows a little more on that one endpoint, deploy/Caddyfile).
INSTAGRAM_VIDEO_MAX_BYTES = int(env("INSTAGRAM_VIDEO_MAX_BYTES", str(100 * 1024 * 1024)))
# The public site with the trial form (the link sent in the Direct message). Empty → the origin of
# TELEGRAM_MINIAPP_URL (the same frontend serves both).
PUBLIC_SITE_URL = env("PUBLIC_SITE_URL", "")
TMA_ACCESS_LIFETIME_SECONDS = 15 * 60
TMA_REFRESH_LIFETIME_SECONDS = 24 * 3600

# AI assistant: "none" = quick questions only (free text 503); "anthropic" = Claude; "ollama" = local model.
ASSISTANT_PROVIDER = env("ASSISTANT_PROVIDER", "none")
ASSISTANT_API_KEY = env("ASSISTANT_API_KEY", "")
ASSISTANT_MODEL = env("ASSISTANT_MODEL", "claude-opus-5-5")
ASSISTANT_EFFORT = env("ASSISTANT_EFFORT", "medium")  # low | medium | high
ASSISTANT_OLLAMA_URL = env("ASSISTANT_OLLAMA_URL", "http://localhost:11434")
ASSISTANT_OLLAMA_MODEL = env("ASSISTANT_OLLAMA_MODEL", "qwen3:14b")

# Receipt PDF fonts (TTF covering Uzbek Latin + Cyrillic); empty = auto-detect.
RECEIPT_FONT_REGULAR = env("RECEIPT_FONT_REGULAR", "")
RECEIPT_FONT_BOLD = env("RECEIPT_FONT_BOLD", "")
