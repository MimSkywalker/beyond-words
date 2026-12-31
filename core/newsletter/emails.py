"""The emails of the newsletter. Every link in them has the full address of the site."""

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.utils.translation import gettext, override

from core.links import page_url
from core.models import SiteSettings


def build_email(language, subject, template, recipient, context, headers=None):
    """Make an email with an HTML part and a plain text part. The language must be active."""
    is_persian = language == "fa"
    context = {
        "site": SiteSettings.load(),
        "language": language,
        "direction": "rtl" if is_persian else "ltr",
        # Some mail programs do not know the words "start" and "end".
        "side": "right" if is_persian else "left",
        "subject": subject,
        **context,
    }
    email = EmailMultiAlternatives(
        # A line break could add a header to the email.
        subject=" ".join(subject.split()),
        body=render_to_string(f"newsletter/{template}.txt", context),
        to=[recipient],
        headers=headers,
    )
    email.attach_alternative(render_to_string(f"newsletter/{template}.html", context), "text/html")
    return email


def build_confirmation(subscriber):
    language = subscriber.language
    with override(language):
        url = page_url(language, "core:newsletter_confirm", subscriber.confirm_token)
        subject = gettext("Confirm your subscription")
        return build_email(
            language, subject, "confirm_email", subscriber.email, {"confirm_url": url}
        )


def build_already_subscribed(subscriber, language):
    """For a person who signs up again. The page looks the same, so only they learn this."""
    other = "en" if subscriber.language == "fa" else "fa"
    with override(language):
        names = {code: gettext(str(name)) for code, name in settings.LANGUAGES}
        context = {
            "current_name": names[subscriber.language],
            "other_name": names[other],
            "other_url": page_url(other, "core:newsletter"),
            "unsubscribe_url": page_url(language, "core:newsletter_unsubscribe", subscriber.token),
        }
        subject = gettext("You are already subscribed")
        return build_email(language, subject, "already_email", subscriber.email, context)
