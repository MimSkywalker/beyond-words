"""How often one visitor can use a form, counted in the database that every process shares."""

import logging
from datetime import timedelta

from django.db import connection, transaction
from django.utils import timezone

from .models import FormTry

HOUR = timedelta(hours=1)

logger = logging.getLogger(__name__)


def lock_key(ip_hash):
    """Turn the code into the signed 64-bit number that a PostgreSQL lock needs."""
    return int.from_bytes(bytes.fromhex(ip_hash)[:8], signed=True)


def lock_visitor(ip_hash):
    """Let requests of one visitor wait here for each other until the end of the transaction.

    Without this, two of them at the same moment would both count one too few.
    """
    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_advisory_xact_lock(%s)", [lock_key(ip_hash)])


def allow_try(form, ip_hash, per_hour):
    """Count this try and return True, or return False if the visitor reached the limit."""
    if not ip_hash:
        logger.warning("The server gave no visitor address, so the form %s has no limit.", form)
        return True
    with transaction.atomic():
        lock_visitor(ip_hash)
        tries = FormTry.objects.filter(form=form, ip_hash=ip_hash)
        if tries.filter(created_at__gt=timezone.now() - HOUR).count() >= per_hour:
            return False
        FormTry.objects.create(form=form, ip_hash=ip_hash)
    return True


def delete_old_tries():
    """Delete what no limit needs any more, so that nothing about a visitor stays."""
    FormTry.objects.filter(created_at__lte=timezone.now() - HOUR).delete()
