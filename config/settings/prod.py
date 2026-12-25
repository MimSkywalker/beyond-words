"""Settings for the live server."""

from django.core.exceptions import ImproperlyConfigured

from .base import *  # noqa: F403
from .base import STORAGES, env

DEBUG = False
ALLOWED_HOSTS = env.list("DJANGO_ALLOWED_HOSTS")

# Without these, every message of the contact form would silently miss its email.
for name in ["EMAIL_HOST", "DEFAULT_FROM_EMAIL"]:
    if not env(name, default="").strip():
        raise ImproperlyConfigured(f"{name} is missing. Production needs it in .env to send email.")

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
