"""At most 5 messages in an hour from one address, counted in the saved messages."""

import logging
from datetime import timedelta

from django.db import connection, transaction
from django.utils import timezone

from .models import ContactMessage, Service

MESSAGES_PER_HOUR = 5

logger = logging.getLogger(__name__)


def lock_key(ip_hash):
    """Turn the code into the signed 64-bit number that a PostgreSQL lock needs."""
    return int.from_bytes(bytes.fromhex(ip_hash)[:8], signed=True)


def save_within_limit(message):
    """Save the message and return True, or return False if the address reached the limit."""
    with transaction.atomic():
        if message.ip_hash:
            # Messages from one address wait here for each other until the end of the transaction.
            # Without this, two of them at the same moment would both count four and be saved.
            with connection.cursor() as cursor:
                cursor.execute("SELECT pg_advisory_xact_lock(%s)", [lock_key(message.ip_hash)])
            recent = ContactMessage.objects.filter(
                ip_hash=message.ip_hash, created_at__gt=timezone.now() - timedelta(hours=1)
            )
            if recent.count() >= MESSAGES_PER_HOUR:
                return False
        else:
            logger.warning("The server gave no visitor address, so a message has no limit.")
        if message.service:
            # It can be deleted after the form was checked. The message keeps the subject as text.
            services = Service.objects.select_for_update(no_key=True)
            message.service = services.filter(pk=message.service.pk).first()
        message.save()
    return True
