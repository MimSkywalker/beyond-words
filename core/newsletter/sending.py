"""Sending a newsletter in small parts, so that nobody ever gets it twice.

A row is saved as "leaving now" before its email leaves, and as "sent" after it. If something
breaks between the two, nobody knows if the email left. Such a row becomes "not certain" and is
never sent again.
"""

import logging
from collections import Counter
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import timedelta
from smtplib import (
    SMTPDataError,
    SMTPNotSupportedError,
    SMTPRecipientsRefused,
    SMTPSenderRefused,
)

from django.conf import settings
from django.core.mail import get_connection
from django.db import connection as database
from django.db import transaction
from django.db.models import Exists, OuterRef, Q
from django.utils import timezone

from core.models import Delivery, Newsletter, Subscriber

from .emails import build_newsletter
from .items import find_problems

BATCH_SIZE = 20
MAX_TRIES = 3
HOUR = timedelta(hours=1)
# So many refusals one after another mean a problem with the server and not with the addresses.
MAX_REFUSALS_IN_A_ROW = 5
# Any number that no other lock of this database uses.
LOCK = 7_241_905_316
# The server said no, or the address could not even be written: the email surely did not leave.
REFUSALS = (
    SMTPRecipientsRefused,
    SMTPSenderRefused,
    SMTPDataError,
    SMTPNotSupportedError,
    ValueError,
)

Status = Delivery.Status
logger = logging.getLogger(__name__)


class CannotSend(Exception):
    """`problems` are messages for Fateme."""

    def __init__(self, reason, problems=()):
        super().__init__(reason)
        self.reason, self.problems = reason, problems


@dataclass
class Result:
    is_busy: bool = False
    stopped: str = ""
    counts: Counter = field(default_factory=Counter)


# In the panel


def recipients(newsletter):
    return Subscriber.objects.filter(
        status=Subscriber.Status.CONFIRMED, language=newsletter.language
    ).order_by("pk")


def queue(newsletter):
    """Fix the recipients of a draft and return their number. The command sends the emails."""
    with transaction.atomic():
        # A second click waits here, and then finds that this is not a draft any more.
        newsletter = Newsletter.objects.select_for_update().get(pk=newsletter.pk)
        if newsletter.status != Newsletter.Status.DRAFT:
            raise CannotSend("not_draft")
        if problems := find_problems(newsletter):
            raise CannotSend("items", problems)
        rows = [
            Delivery(newsletter=newsletter, subscriber=person) for person in recipients(newsletter)
        ]
        if not rows:
            raise CannotSend("nobody")
        Delivery.objects.bulk_create(rows, batch_size=500)
        newsletter.status = Newsletter.Status.QUEUED
        newsletter.queued_at = timezone.now()
        newsletter.save()
    return len(rows)


def try_again(newsletter):
    """Put only the failed emails back in the queue, and return their number."""
    with transaction.atomic():
        newsletter = Newsletter.objects.select_for_update().get(pk=newsletter.pk)
        failed = newsletter.deliveries.filter(status=Status.FAILED)
        is_reader = Q(
            subscriber__status=Subscriber.Status.CONFIRMED,
            subscriber__language=newsletter.language,
        )
        readers = list(failed.filter(is_reader).values_list("pk", flat=True))
        failed.exclude(pk__in=readers).update(status=Status.SKIPPED)
        # `tried_at` stays: the hourly limit still counts the last try.
        count = failed.filter(pk__in=readers).update(status=Status.WAITING, tries=0)
        if count:
            newsletter.status = Newsletter.Status.QUEUED
            newsletter.finished_at = None
            newsletter.save()
    return count


# In the command


@contextmanager
def only_run():
    """Give True to one run at a time. PostgreSQL frees the lock when the process ends."""
    with database.cursor() as cursor:
        cursor.execute("SELECT pg_try_advisory_lock(%s)", [LOCK])
        is_first = cursor.fetchone()[0]
    try:
        yield is_first
    finally:
        if is_first:
            with database.cursor() as cursor:
                cursor.execute("SELECT pg_advisory_unlock(%s)", [LOCK])


def send_waiting():
    """Send the next emails of all newsletters, as many as the limits allow."""
    with only_run() as is_first:
        if not is_first:
            return Result(is_busy=True)
        # No other run is working, so these are from a run that broke.
        broken = Delivery.objects.filter(status=Status.SENDING).update(status=Status.UNCERTAIN)
        result = Result(counts=Counter({Status.UNCERTAIN: broken}))
        send_batch(result)
        finish_newsletters()
        return result


def send_batch(result):
    recent = Delivery.objects.filter(tried_at__gt=timezone.now() - HOUR).count()
    room = min(BATCH_SIZE, settings.NEWSLETTER_HOURLY_LIMIT - recent)
    refused_in_a_row = 0
    mail = get_connection()
    try:
        while room > 0 and (delivery := next_delivery()):
            if not is_still_reader(delivery):
                finish(delivery, Status.SKIPPED, result)
                continue
            # If the template has a mistake, this fails before any row is changed.
            email = build_newsletter(delivery.newsletter, delivery.subscriber)
            try:
                mail.open()
            except Exception as error:
                stop(result, "The mail server does not answer", error)
                return
            delivery.status, delivery.tried_at = Status.SENDING, timezone.now()
            delivery.tries += 1
            delivery.save()
            room -= 1
            try:
                mail.send_messages([email])
            except REFUSALS as error:
                close(mail)
                logger.warning("An email of a newsletter was refused (%s).", type(error).__name__)
                is_last = delivery.tries >= MAX_TRIES
                finish(delivery, Status.FAILED if is_last else Status.WAITING, result)
                refused_in_a_row += 1
                if refused_in_a_row >= MAX_REFUSALS_IN_A_ROW:
                    stop(result, "The mail server refuses every email", error)
                    return
            except Exception as error:
                finish(delivery, Status.UNCERTAIN, result)
                stop(result, "The connection broke while an email was leaving", error)
                return
            else:
                finish(delivery, Status.SENT, result)
                refused_in_a_row = 0
    finally:
        close(mail)


def next_delivery():
    """Return the next email. A refused one waits an hour, so the others are not held up."""
    is_due = Q(tried_at=None) | Q(tried_at__lte=timezone.now() - HOUR)
    waiting = Delivery.objects.filter(
        is_due, status=Status.WAITING, newsletter__status=Newsletter.Status.QUEUED
    )
    return (
        waiting.select_related("newsletter", "subscriber")
        .order_by("newsletter__queued_at", "newsletter", "tries", "pk")
        .first()
    )


def is_still_reader(delivery):
    """A person can leave, change the language or be deleted after the newsletter is queued."""
    person = delivery.subscriber
    return (
        person is not None
        and person.status == Subscriber.Status.CONFIRMED
        and person.language == delivery.newsletter.language
    )


def finish(delivery, status, result):
    delivery.status = status
    delivery.save(update_fields=["status"])
    result.counts[status] += 1


def stop(result, reason, error):
    # Only the type: the text of a mail error can hold addresses.
    result.stopped = f"{reason} ({type(error).__name__})."
    logger.error("Sending the newsletter stopped. %s", result.stopped)


def close(mail):
    try:
        mail.close()
    except Exception as error:
        logger.warning("The mail connection did not close well (%s).", type(error).__name__)


def finish_newsletters():
    open_rows = Delivery.objects.filter(
        newsletter=OuterRef("pk"), status__in=[Status.WAITING, Status.SENDING]
    )
    Newsletter.objects.filter(~Exists(open_rows), status=Newsletter.Status.QUEUED).update(
        status=Newsletter.Status.SENT, finished_at=timezone.now()
    )
