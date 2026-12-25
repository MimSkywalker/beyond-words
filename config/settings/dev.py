"""Settings for local development."""

from .base import *  # noqa: F403
from .base import EMAIL_HOST, env

# Start the server with DJANGO_DEBUG=off to see the real 404 and 500 pages.
DEBUG = env.bool("DJANGO_DEBUG", default=True)
# Keep serving static files from their source folders in that case too.
WHITENOISE_USE_FINDERS = True
WHITENOISE_AUTOREFRESH = True
ALLOWED_HOSTS = ["localhost", "127.0.0.1", "[::1]"]

# Without a mail server in .env, emails are printed in the terminal of the server.
if not EMAIL_HOST:
    EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"

STYLEGUIDE = True
