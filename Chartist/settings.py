import logging
import sys

import sentry_sdk
from sentry_sdk.integrations.logging import LoggingIntegration
from importlib.util import find_spec
from pathlib import Path
from types import ModuleType
from typing import TYPE_CHECKING
from celery.schedules import crontab

if TYPE_CHECKING:
    from sentry_sdk._types import DataCollectionUserOptions

local_secrets: ModuleType | None
try:
    from .secrets import local as local_secrets
except ImportError:
    local_secrets = None
    raise ValueError("NO SECRETS LOADED")

if local_secrets:
    BASE_DIR = local_secrets.BASE_DIR
else:
    BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = (
    local_secrets.SECRET_KEY if local_secrets else "django-insecure-dev"
)
DEBUG = local_secrets.DEBUG if local_secrets else True
ALLOWED_HOSTS = (
    local_secrets.ALLOWED_HOSTS if local_secrets else ["127.0.0.1", "localhost"]
)
DATABASES = (
    local_secrets.DATABASES
    if local_secrets
    else {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }
)
# Application definition

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "rest_framework",
    "django_filters",
    "django_celery_beat",
    "scraper",
    "analyzer",
    "api",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.locale.LocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "Chartist.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.template.context_processors.i18n",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "Chartist.wsgi.application"


# Password validation
# https://docs.djangoproject.com/en/5.2/ref/settings/#auth-password-validators

AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.CommonPasswordValidator",
    },
    {
        "NAME": "django.contrib.auth.password_validation.NumericPasswordValidator",
    },
]


REST_FRAMEWORK = {
    "DEFAULT_FILTER_BACKENDS": [
        "django_filters.rest_framework.DjangoFilterBackend",
        "rest_framework.filters.OrderingFilter",
    ],
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.LimitOffsetPagination",
    "PAGE_SIZE": 100,
}

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
        },
    },
    "root": {
        "handlers": ["console"],
        "level": "INFO",
    },
}

# Internationalization
# https://docs.djangoproject.com/en/5.2/topics/i18n/

# The language picked in the header (kept in a cookie), else the browser's
# language, else Dutch (Django's LocaleMiddleware).
LANGUAGE_CODE = "nl"
LANGUAGES = [
    ("nl", "Nederlands"),
    ("en", "English"),
]
LOCALE_PATHS = [Path(__file__).resolve().parent.parent / "locale"]

TIME_ZONE = "Europe/Amsterdam"

USE_I18N = True

USE_TZ = True


# Static files (CSS, JavaScript, Images)
# https://docs.djangoproject.com/en/5.2/howto/static-files/

STATIC_URL = "static/"

# Default primary key field type
# https://docs.djangoproject.com/en/5.2/ref/settings/#default-auto-field

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Celery Settings
CELERY_ENABLE_UTC = True
CELERY_TIMEZONE = TIME_ZONE
# When the nightly update runs (cron syntax, in TIME_ZONE). Used by Celery
# beat and by the Sentry cron monitor; a cron job or scheduled job that runs
# `manage.py nightly_update` must use the same time.
NIGHTLY_UPDATE_CRON = "15 0 * * *"
CELERY_BEAT_SCHEDULE = {
    "import_and_analyze": {
        "task": "scraper.tasks.import_and_analyze",
        "schedule": crontab.from_string(NIGHTLY_UPDATE_CRON),
    },
}
CELERY_BROKER_URL = "redis://127.0.0.1:6379/0"


# Debug Toolbar Settings
# Only loaded when installed (requirements/dev.txt) and running in DEBUG mode.
DEBUG_TOOLBAR = DEBUG and find_spec("debug_toolbar") is not None
if DEBUG_TOOLBAR:
    INSTALLED_APPS.append("debug_toolbar")
    MIDDLEWARE.insert(0, "debug_toolbar.middleware.DebugToolbarMiddleware")

INTERNAL_IPS = [
    "127.0.0.1",
]


# Sentry: error reports and the nightly cron monitor. Off without a DSN, and
# while the tests run (they raise errors on purpose).
SENTRY_DSN: str = (
    ""
    if sys.argv[1:2] == ["test"]
    else getattr(local_secrets, "SENTRY_DSN", "")
)
# The SDK collects visitor details by default; keep them out: no IP
# addresses or user, no cookies, no request bodies. Behind a proxy the
# visitor's IP is in a header (X-Forwarded-For, X-Real-IP, DO-Connecting-IP,
# ...), so those are filtered as well. Checked in analyzer/tests/test_sentry.py.
SENTRY_DATA_COLLECTION: "DataCollectionUserOptions" = {
    "user_info": False,
    "cookies": {"mode": "off"},
    "http_bodies": [],
    "http_headers": {
        "request": {"mode": "denylist", "terms": ["forwarded", "-ip"]}
    },
}
if SENTRY_DSN:
    sentry_sdk.init(
        dsn=SENTRY_DSN,
        # The release is the git commit (or SENTRY_RELEASE when deployed
        # without .git).
        environment="development" if DEBUG else "production",
        data_collection=SENTRY_DATA_COLLECTION,
        # Performance traces: every request while developing, one in ten in
        # production (enough for a low-traffic site, within the free quota).
        traces_sample_rate=1.0 if DEBUG else 0.1,
        # Sentry Logs: what the app logs at INFO and above (import progress,
        # warnings). These hold no visitor details.
        integrations=[LoggingIntegration(level=logging.INFO)],
        _experiments={"agent_setup_complete": True},
    )
