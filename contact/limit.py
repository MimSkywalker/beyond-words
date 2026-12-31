"""At most 5 messages in an hour from one address, counted in the saved messages."""

import logging
from datetime import timedelta

from django.db import transaction
from django.utils import timezone

from core.limit import lock_visitor

from .models import ContactMessage, Service

MESSAGES_PER_HOUR = 5

logger = logging.getLogger(__name__)


def save_within_limit(message):
    """Save the message and return True, or return False if the address reached the limit."""
    with transaction.atomic():
        if message.ip_hash:
            lock_visitor(message.ip_hash)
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
