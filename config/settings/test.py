"""Settings for the automated tests."""

from .base import *  # noqa: F403
from .base import INSTALLED_APPS

DEBUG = False
STYLEGUIDE = True

# A small app with real models, to test the abstract base models of core.
INSTALLED_APPS = [*INSTALLED_APPS, "tests.testapp"]

# A weak but fast hasher: the tests never store real passwords.
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]

# Find static files in their source folders, without running collectstatic.
WHITENOISE_USE_FINDERS = True
WHITENOISE_AUTOREFRESH = True
