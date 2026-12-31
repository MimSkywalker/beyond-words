"""Settings for the live server."""

from django.core.exceptions import ImproperlyConfigured

from .base import *  # noqa: F403
from .base import SITE_URL, STORAGES, env

DEBUG = False
ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS")

# Without these, every message of the contact form would silently miss its email.
for name in ["EMAIL_HOST", "DEFAULT_FROM_EMAIL"]:
    if not env(name, default="").strip():
        raise ImproperlyConfigured(f"{name} is missing. Production needs it in .env to send email.")

# With http://, every link in an email would be redirected, and the one-click request of a mail
# service to unsubscribe a person would be lost.
if not env("SITE_URL", default="").strip() or not SITE_URL.startswith("https://"):
    raise ImproperlyConfigured("SITE_URL is missing. Production needs it with https:// in .env.")

SECURE_SSL_REDIRECT = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
# HSTS stays off until the site runs on its final domain with HTTPS,
# because browsers remember it and it cannot be undone quickly.

STORAGES = {
    **STORAGES,
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
}

# Without this, Django hides errors when DEBUG is off.
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "WARNING"},
}
