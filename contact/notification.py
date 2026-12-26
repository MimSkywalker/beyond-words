"""The email that tells Fateme about a new message. The message is already saved by then."""

import logging

from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.utils.translation import gettext, override

from core.formatting import get_direction
from core.models import SiteSettings

from .models import mailto

logger = logging.getLogger(__name__)


def one_line(text):
    """Remove line breaks, which could add a header to the email or a false line to its text."""
    return " ".join(text.split())


def build_email(message, recipient, panel_url):
    # Always Persian, also for a message from the English page.
    with override("fa"):
        name, subject = one_line(message.name), one_line(message.subject)
        body_direction = get_direction(message.body)
        context = {
            "message": message,
            "name": name,
            "name_direction": get_direction(name),
            "body_direction": body_direction,
            # Some mail programs do not know the word "start".
            "body_side": "left" if body_direction == "ltr" else "right",
            "subject": subject,
            "email_link": mailto(message.email),
            "phone": one_line(message.phone),
            "panel_url": panel_url,
        }
        email = EmailMultiAlternatives(
            subject=gettext("New message from %(name)s: %(subject)s")
            % {"name": name, "subject": subject},
            body=render_to_string("contact/email.txt", context),
            to=[recipient],
            # So that "Reply" in the mail program answers the visitor.
            reply_to=[message.email],
        )
        email.attach_alternative(render_to_string("contact/email.html", context), "text/html")
    return email


def send_notification(message, panel_url):
    """Send the email. A problem is only logged: the visitor has nothing to do with it."""
    site_settings = SiteSettings.load()
    recipient = site_settings.message_email or site_settings.email
    if not recipient:
        logger.warning(
            "No email was sent for contact message %s: the site settings have no address.",
            message.pk,
        )
        return
    try:
        build_email(message, recipient, panel_url).send()
    except Exception as error:
        # Only the type: the text of a mail error can hold addresses and parts of the message.
        logger.error(
            "The email for contact message %s could not be sent (%s).",
            message.pk,
            type(error).__name__,
        )
