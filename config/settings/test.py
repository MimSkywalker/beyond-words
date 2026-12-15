"""Settings for the automated tests."""

from .base import *  # noqa: F403

DEBUG = False

# A weak but fast hasher: the tests never store real passwords.
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]

# Find static files in their source folders, without running collectstatic.
WHITENOISE_USE_FINDERS = True
WHITENOISE_AUTOREFRESH = True
