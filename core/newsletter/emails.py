"""The emails of the newsletter. Every link in them has the full address of the site."""

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.templatetags.static import static
from django.utils.translation import gettext, override

from core.formatting import format_minutes, format_reading_time
from core.links import full_url, page_url
from core.models import SiteSettings

from .items import EPISODE_SIZE, LESSON_SIZE, email_image, is_school_on, visible_items
from .text import render_body, to_plain_text


def email_context(language, subject):
    """Return what the base template of the emails needs."""
    is_persian = language == "fa"
    return {
        "site": SiteSettings.load(),
        "language": language,
        "direction": "rtl" if is_persian else "ltr",
        # Some mail programs do not know the words "start" and "end".
        "side": "right" if is_persian else "left",
        "other_side": "left" if is_persian else "right",
        "banner_url": full_url(static(f"images/newsletter-{language}.png")),
        "subject": subject,
    }


def build_email(language, subject, template, recipient, context, headers=None):
    """Make an email with an HTML part and a plain text part. The language must be active."""
    context = email_context(language, subject) | context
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


def newsletter_context(newsletter):
    """Return what every reader gets, without anything personal. The language must be active."""
    lessons, episodes = visible_items(newsletter)
    body, _warnings = render_body(newsletter)
    return {
        "summary": newsletter.summary,
        "body": body,
        "body_text": to_plain_text(body),
        "lessons": [
            {
                "title": lesson.title,
                "details": [lesson.topic.name, format_reading_time(lesson.reading_time or 1)],
                "url": full_url(lesson.get_absolute_url()),
                "image": email_image(lesson.cover, LESSON_SIZE),
            }
            for lesson in lessons
        ],
        "episodes": [
            {
                "title": episode.title,
                "details": [episode.label, format_minutes(episode.duration)],
                "url": full_url(episode.get_absolute_url()),
                "image": email_image(
                    episode.cover or SiteSettings.load().podcast_cover, EPISODE_SIZE
                ),
            }
            for episode in episodes
        ],
        "all_url": page_url(newsletter.language, "school:index") if is_school_on() else "",
    }


def build_newsletter(newsletter, subscriber):
    """Make the email of one subscriber. What is hidden at this moment is not in it."""
    language = newsletter.language
    url = page_url(language, "core:newsletter_unsubscribe", subscriber.token)
    with override(language):
        context = newsletter_context(newsletter) | {
            "unsubscribe_url": url,
            "web_url": page_url(language, "core:newsletter_web", newsletter.public_id),
        }
        # With these, the mail program has its own button (RFC 2369 and RFC 8058).
        headers = {
            "List-Unsubscribe": f"<{url}>",
            "List-Unsubscribe-Post": "List-Unsubscribe=One-Click",
        }
        subject = newsletter.subject
        return build_email(
            language, subject, "newsletter_email", subscriber.email, context, headers
        )


def build_test(newsletter, recipient):
    """Make the email for Fateme. It never has the link of a real subscriber."""
    language = newsletter.language
    with override(language):
        context = newsletter_context(newsletter) | {
            # A page that changes nothing.
            "unsubscribe_url": page_url(language, "core:newsletter"),
            "web_url": page_url(language, "core:newsletter_web", newsletter.public_id),
        }
        email = build_email(language, newsletter.subject, "newsletter_email", recipient, context)
        email.subject = gettext("Test: %(subject)s") % {"subject": email.subject}
        return email
