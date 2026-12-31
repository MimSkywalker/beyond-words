"""Settings shared by every environment."""

from pathlib import Path

import environ
from django.core.exceptions import ImproperlyConfigured
from django.utils.translation import gettext_lazy as _

from .unfold import UNFOLD  # noqa: F401

BASE_DIR = Path(__file__).resolve().parent.parent.parent

env = environ.Env()
# Real environment variables win over the values in the file.
env.read_env(BASE_DIR / ".env")

SECRET_KEY = env("DJANGO_SECRET_KEY")

INSTALLED_APPS = [
    # Both must come before the admin, which they extend.
    "modeltranslation",
    "unfold",
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.sitemaps",
    # Let WhiteNoise serve static files in development too, as in production.
    "whitenoise.runserver_nostatic",
    "django.contrib.staticfiles",
    # Site apps
    "core",
    "resume",
    "contact",
    "school",
    "publications",
    "journal",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "core.middleware.UrlLocaleMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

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
                "core.context_processors.site",
            ],
        },
    },
]

# Every value is required, so a missing one fails at startup
# instead of silently connecting to the wrong server.
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": env("DB_NAME"),
        "USER": env("DB_USER"),
        "PASSWORD": env("DB_PASSWORD"),
        "HOST": env("DB_HOST"),
        "PORT": env.int("DB_PORT"),
        # Give up after 5 seconds. The default is over 2 minutes, with the visitor waiting.
        "OPTIONS": {"connect_timeout": 5},
    }
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "fa"
LANGUAGES = [("fa", _("Persian")), ("en", _("English"))]
# An empty translation shows the Persian text, unless a model turns this off.
MODELTRANSLATION_DEFAULT_LANGUAGE = "fa"
MODELTRANSLATION_FALLBACK_LANGUAGES = ("fa",)
LOCALE_PATHS = [BASE_DIR / "locale"]
TIME_ZONE = "Asia/Tehran"
USE_I18N = True
USE_TZ = True

# The page with the sample text and the editors. Only development and the tests turn it on.
STYLEGUIDE = False

STATIC_URL = "static/"
STATICFILES_DIRS = [BASE_DIR / "static"]
STATIC_ROOT = BASE_DIR / "staticfiles"

MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"

# The port of the development server. The demo audio needs a full address, so it depends on this.
DEV_PORT = env.int("DEV_PORT", default=8010)

# The address of the site for links in emails, which are also sent without a request.
SITE_URL = env("SITE_URL", default=f"http://localhost:{DEV_PORT}").strip().rstrip("/")
if not SITE_URL.startswith(("http://", "https://")) or SITE_URL.count("/") != 2:
    raise ImproperlyConfigured("SITE_URL must look like https://example.com, without a path.")

# Where uploaded files are kept. Cloud storage is added here before the public launch.
MEDIA_BACKENDS = {"local": "django.core.files.storage.FileSystemStorage"}
MEDIA_STORAGE = env("MEDIA_STORAGE", default="local")
if MEDIA_STORAGE not in MEDIA_BACKENDS:
    raise ImproperlyConfigured(
        f"MEDIA_STORAGE is {MEDIA_STORAGE!r}, but it must be one of: {', '.join(MEDIA_BACKENDS)}."
    )

STORAGES = {
    "default": {"BACKEND": MEDIA_BACKENDS[MEDIA_STORAGE]},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}

# How many proxies of ours stand before the site and add to X-Forwarded-For. The limit of the
# contact form needs the real address of the visitor. With 0, that header is not trusted at all.
TRUSTED_PROXY_COUNT = env.int("TRUSTED_PROXY_COUNT", default=0)
if TRUSTED_PROXY_COUNT < 0:
    raise ImproperlyConfigured("TRUSTED_PROXY_COUNT must be 0 or more.")

# The mail server. Development needs none, and production does not start without one.
EMAIL_HOST = env("EMAIL_HOST", default="")
EMAIL_PORT = env.int("EMAIL_PORT", default=25)
EMAIL_HOST_USER = env("EMAIL_HOST_USER", default="")
EMAIL_HOST_PASSWORD = env("EMAIL_HOST_PASSWORD", default="")
EMAIL_USE_TLS = env.bool("EMAIL_USE_TLS", default=False)
EMAIL_USE_SSL = env.bool("EMAIL_USE_SSL", default=False)
if EMAIL_USE_TLS and EMAIL_USE_SSL:
    raise ImproperlyConfigured("Only one of EMAIL_USE_TLS and EMAIL_USE_SSL can be on.")
# Seconds for each step with the mail server. The visitor waits for it after sending a message.
EMAIL_TIMEOUT = env.int("EMAIL_TIMEOUT", default=5)
# The most emails of the newsletter in any 60 minutes. It must be below the limit of the mail
# server, because the emails of the forms are not counted.
NEWSLETTER_HOURLY_LIMIT = env.int("NEWSLETTER_HOURLY_LIMIT", default=100)
if NEWSLETTER_HOURLY_LIMIT < 1:
    raise ImproperlyConfigured("NEWSLETTER_HOURLY_LIMIT must be 1 or more.")
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", default="webmaster@localhost")
