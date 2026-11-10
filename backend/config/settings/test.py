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
