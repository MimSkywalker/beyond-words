import logging

from django.db import Error, connection
from django.shortcuts import render

logger = logging.getLogger(__name__)


def database_is_available():
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except Error:
        # The details go to the log only, never to the visitor.
        logger.exception("The database is not available.")
        return False
    return True


def hello(request):
    """Temporary page that shows the site runs and reaches its database."""
    database_ok = database_is_available()
    return render(
        request,
        "core/hello.html",
        {"database_ok": database_ok},
        status=200 if database_ok else 503,
    )
