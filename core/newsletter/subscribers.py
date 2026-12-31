"""Signing up in two steps, and leaving. Nothing here tells a visitor who is a subscriber."""

import logging
from datetime import timedelta

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from core.models import Subscriber, new_token

from .emails import build_already_subscribed, build_confirmation

CONFIRM_DAYS = 7
DELETE_AFTER_DAYS = 30
# Nobody can fill the inbox of another person with our emails.
EMAIL_WAIT = timedelta(minutes=10)

logger = logging.getLogger(__name__)


def is_link_open(subscriber):
    age = timezone.now() - subscriber.requested_at
    return bool(subscriber.confirm_token) and age < timedelta(days=CONFIRM_DAYS)


def sign_up(address, language):
    """Send the email of the second step. Every address gets one email and takes the same time."""
    now = timezone.now()
    with transaction.atomic():
        subscriber, _created = Subscriber.objects.select_for_update().get_or_create(
            email=address.lower(), defaults={"language": language}
        )
        if subscriber.status != Subscriber.Status.CONFIRMED:
            # An earlier email with an open link keeps working.
            if not is_link_open(subscriber):
                subscriber.confirm_token = new_token()
            subscriber.language = language
        # A confirmed subscriber stays as they are: anyone can type their address here.
        subscriber.requested_at = now
        last_email_at = subscriber.last_email_at
        is_waiting = last_email_at is not None and now - last_email_at < EMAIL_WAIT
        if not is_waiting:
            # Before the email, so that two requests at the same moment send only one.
            subscriber.last_email_at = now
        subscriber.save()
    if is_waiting:
        return
    try:
        if subscriber.status == Subscriber.Status.CONFIRMED:
            build_already_subscribed(subscriber, language).send()
        else:
            build_confirmation(subscriber).send()
    except Exception as error:
        # Only the type: the text of a mail error can hold the address.
        logger.error("The email of a newsletter sign-up was not sent (%s).", type(error).__name__)
        # So that the visitor can try again at once.
        Subscriber.objects.filter(pk=subscriber.pk, last_email_at=now).update(
            last_email_at=last_email_at
        )


def find_by_confirm_token(token):
    """Return the subscriber of a link that still works, or None."""
    subscriber = Subscriber.objects.filter(confirm_token=token).first()
    if subscriber is None:
        return None
    # After the confirmation, a second click only shows the same result.
    is_done = subscriber.status == Subscriber.Status.CONFIRMED
    return subscriber if is_done or is_link_open(subscriber) else None


def confirm(token):
    """Finish the sign-up. Return False if the link does not work."""
    with transaction.atomic():
        Subscriber.objects.select_for_update().filter(confirm_token=token).first()
        subscriber = find_by_confirm_token(token)
        if subscriber is None:
            return False
        if subscriber.status != Subscriber.Status.CONFIRMED:
            subscriber.status = Subscriber.Status.CONFIRMED
            subscriber.confirmed_at = timezone.now()
            subscriber.unsubscribed_at = None
            subscriber.save()
    return True


def unsubscribe(token):
    """Stop all newsletters for this person. Return False if the link does not work."""
    with transaction.atomic():
        subscriber = Subscriber.objects.select_for_update().filter(token=token).first()
        if subscriber is None:
            return False
        if subscriber.status != Subscriber.Status.UNSUBSCRIBED:
            subscriber.status = Subscriber.Status.UNSUBSCRIBED
            subscriber.unsubscribed_at = timezone.now()
        # An old confirmation email cannot undo this.
        subscriber.confirm_token = None
        subscriber.save()
    return True


def delete_unconfirmed():
    """Delete the addresses that nobody confirmed. Return their number."""
    old = Q(requested_at__lte=timezone.now() - timedelta(days=DELETE_AFTER_DAYS))
    # A person who confirmed once and left later is "unsubscribed", so they are not here.
    return Subscriber.objects.filter(old, status=Subscriber.Status.WAITING).delete()[0]
