import os
from pathlib import Path

from celery.schedules import crontab
from django.core.exceptions import ImproperlyConfigured

BASE_DIR = Path(__file__).resolve().parent.parent
DEBUG = os.environ.get("MARKET_DEBUG", "1") == "1"
SECRET_KEY = os.environ.get("MARKET_SECRET_KEY", "")
if DEBUG and not SECRET_KEY:
    SECRET_KEY = "local-development-only-not-for-hosted-use"
if not SECRET_KEY:
    raise RuntimeError("Configure MARKET_SECRET_KEY before running with MARKET_DEBUG=0.")
MOCKPAY_WEBHOOK_SECRET = os.environ.get("MOCKPAY_WEBHOOK_SECRET", "")
if not MOCKPAY_WEBHOOK_SECRET:
    if not DEBUG:
        raise ImproperlyConfigured("Configure MOCKPAY_WEBHOOK_SECRET before running with MARKET_DEBUG=0.")
    MOCKPAY_WEBHOOK_SECRET = "dev-mockpay-secret"

ALLOWED_HOSTS = [
    host.strip()
    for host in os.environ.get("MARKET_ALLOWED_HOSTS", "127.0.0.1,localhost").split(",")
    if host.strip()
]

INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "drf_spectacular",
    "channels",
    "market.apps.MarketConfig",
]
MIDDLEWARE = [
    "market.observability.ObservabilityMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
MARKET_METRICS = os.environ.get("MARKET_METRICS", "1") == "1"
MARKET_METRICS_TOKEN = os.environ.get("MARKET_METRICS_TOKEN", "")
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {"json": {"()": "market.observability.JsonLogFormatter"}},
    "handlers": {"json_console": {"class": "logging.StreamHandler", "formatter": "json"}},
    "loggers": {
        "market": {"handlers": ["json_console"], "level": "INFO", "propagate": False},
        "campus_market": {"handlers": ["json_console"], "level": "INFO", "propagate": False},
    },
}
ROOT_URLCONF = "campus_market.urls"
WSGI_APPLICATION = "campus_market.wsgi.application"
ASGI_APPLICATION = "campus_market.asgi.application"
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ]
        },
    }
]
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": os.environ.get("MARKET_DB_PATH", str(BASE_DIR / "db.sqlite3")),
        "OPTIONS": {"timeout": 10, "transaction_mode": "IMMEDIATE"},
        # Separate on-disk connections model SQLite's locking during the threaded tests.
        "TEST": {"NAME": str(BASE_DIR / f".test-{os.getpid()}.sqlite3")},
    }
}
if os.environ.get("MARKET_DB_ENGINE") == "mysql":
    DATABASES["default"] = {
        "ENGINE": "django.db.backends.mysql",
        "NAME": os.environ.get("MYSQL_DATABASE", "shiji"),
        "USER": os.environ.get("MYSQL_USER", "shiji"),
        "PASSWORD": os.environ["MYSQL_PASSWORD"],
        "HOST": os.environ.get("MYSQL_HOST", "127.0.0.1"),
        "PORT": os.environ.get("MYSQL_PORT", "3309"),
        "OPTIONS": {"charset": "utf8mb4", "init_command": "SET sql_mode='STRICT_TRANS_TABLES'"},
        "CONN_MAX_AGE": 0,
    }
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation." + validator}
    for validator in [
        "UserAttributeSimilarityValidator",
        "MinimumLengthValidator",
        "CommonPasswordValidator",
        "NumericPasswordValidator",
    ]
]
LOGIN_URL = "login"
LOGIN_REDIRECT_URL = "catalog"
LOGOUT_REDIRECT_URL = "catalog"
LANGUAGE_CODE = "zh-hans"
TIME_ZONE = "Asia/Shanghai"
USE_I18N = True
USE_TZ = True
STATIC_URL = "/static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
TEST_RUNNER = "market.test_runner.MarketplaceTestRunner"
SESSION_COOKIE_SECURE = not DEBUG
CSRF_COOKIE_SECURE = not DEBUG
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
PRODUCTION_PROXY = not DEBUG and os.environ.get("MARKET_PRODUCTION") == "1"
if PRODUCTION_PROXY:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = True
    # Prometheus uses the private Compose network; Nginx blocks the route externally.
    SECURE_REDIRECT_EXEMPT = [r"^metrics/$"]
    SECURE_HSTS_SECONDS = 31536000

MEDIA_ROOT = BASE_DIR / "media"
MEDIA_URL = "/media/"
# Only the local demo launcher enables passwordless access to the two demo accounts.
DEMO_MODE = DEBUG and os.environ.get("MARKET_DEMO") == "1"
MARKET_USE_SPA = os.environ.get("MARKET_USE_SPA") == "1"
MARKET_BENCHMARK = DEMO_MODE and os.environ.get("MARKET_BENCHMARK") == "1"
TEMPLATES[0]["OPTIONS"]["context_processors"].append("market.context.demo_mode")

# The model endpoint deliberately stays on the same machine.
SELL_MODEL_ORIGIN = os.environ.get("SELL_MODEL_ORIGIN", "http://127.0.0.1:8097")
SELL_MODEL_NAME = "Qwen3.5-0.8B"
SELL_MODEL_TIMEOUT = 60
SELL_TOOL_CALLING = os.environ.get("SELL_TOOL_CALLING") == "1"
SELL_EMBED_ORIGIN = os.environ.get("SELL_EMBED_ORIGIN", "http://127.0.0.1:8098")
SELL_EMBED_MODEL = os.environ.get("SELL_EMBED_MODEL", "bge-small-zh-v1.5")
SELL_REVISE_MAX_TURNS = int(os.environ.get("SELL_REVISE_MAX_TURNS", "10"))
SELL_EMBED_TIMEOUT = float(os.environ.get("SELL_EMBED_TIMEOUT", "2.0"))
SELL_EMBED_COOLDOWN = int(os.environ.get("SELL_EMBED_COOLDOWN", "30"))
SELL_EMBED_CACHE_TTL = int(os.environ.get("SELL_EMBED_CACHE_TTL", "86400"))
SELL_EMBED_QUERY_PREFIX = os.environ.get("SELL_EMBED_QUERY_PREFIX", "0") == "1"
SELL_PRICING_MODE = os.environ.get(
    "SELL_PRICING_MODE", "hybrid" if os.environ.get("SELL_EMBED_ORIGIN") else "tfidf"
)
SELL_PRICING_LEXICAL_WEIGHT = float(os.environ.get("SELL_PRICING_LEXICAL_WEIGHT", "0.65"))

REDIS_URL = os.environ.get("MARKET_REDIS_URL", "")
CACHES = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache", "LOCATION": "shiji-local"}}
CHANNEL_LAYERS = {"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}}
if REDIS_URL:
    CACHES["default"] = {
        "BACKEND": "django.core.cache.backends.redis.RedisCache",
        "LOCATION": REDIS_URL,
        "KEY_PREFIX": "shiji",
        "OPTIONS": {"socket_connect_timeout": 0.35, "socket_timeout": 0.5},
    }
    CHANNEL_LAYERS["default"] = {
        "BACKEND": "channels_redis.core.RedisChannelLayer",
        "CONFIG": {"hosts": [REDIS_URL], "prefix": "shiji-asgi"},
    }

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["rest_framework.authentication.SessionAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_THROTTLE_CLASSES": ["market.throttles.MarketplaceThrottle"],
    "DEFAULT_THROTTLE_RATES": {"user": "600/min", "seller_draft_create": "10/min", "seller_revise": "20/min"},
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
}
if PRODUCTION_PROXY:
    REST_FRAMEWORK["NUM_PROXIES"] = 1
SPECTACULAR_SETTINGS = {
    "TITLE": "拾集 API",
    "VERSION": "1.0.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "ENUM_NAME_OVERRIDES": {
        "ListingStateEnum": [
            ("on_sale", "在售"),
            ("reserved", "已预订"),
            ("sold", "已售出"),
            ("offline", "已下架"),
        ],
        "OrderStateEnum": [("reserved", "待交接"), ("completed", "已完成"), ("cancelled", "已取消")],
    },
}
ORDER_TTL_HOURS = max(1, int(os.environ.get("MARKET_ORDER_TTL_HOURS", "24")))
CELERY_BROKER_URL = os.environ.get("CELERY_BROKER_URL", REDIS_URL or "memory://")
CELERY_TASK_IGNORE_RESULT = True
CELERY_TIMEZONE = TIME_ZONE
CELERY_BROKER_CONNECTION_RETRY_ON_STARTUP = True
CELERY_BEAT_SCHEDULE = {
    "reconcile-ledger": {"task": "market.tasks.reconcile_ledger_task", "schedule": crontab(hour=3, minute=0)},
    "relay-outbox": {"task": "market.tasks.relay_outbox", "schedule": 5.0},
    "expire-reservations": {
        "task": "market.tasks.expire_reservations",
        "schedule": 60.0,
    },
}
