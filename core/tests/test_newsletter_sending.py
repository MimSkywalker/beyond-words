"""Sending: nobody gets a newsletter twice, and one bad address does not stop the others."""

import logging
import re
from datetime import timedelta
from io import BytesIO, StringIO
from smtplib import SMTPDataError, SMTPRecipientsRefused, SMTPServerDisconnected

import pytest
from django.core.files.base import ContentFile
from django.core.mail.backends.locmem import EmailBackend
from django.core.management import call_command
from django.db import IntegrityError, connection, connections, transaction
from django.utils import timezone
from PIL import Image

from core.models import Delivery, FormTry, Newsletter, SiteSettings, Subscriber
from core.newsletter import sending
from core.newsletter.emails import build_newsletter, build_test
from core.newsletter.items import email_image
from core.newsletter.sending import CannotSend, queue, send_waiting, try_again
from core.newsletter.text import render_body
from school.tests.factories import EpisodeFactory, LessonFactory, image_file

from .factories import NewsletterFactory, SubscriberFactory

pytestmark = pytest.mark.django_db

Status = Delivery.Status
HOUR = timedelta(hours=1)


@pytest.fixture(autouse=True)
def site(settings, db):
    settings.SITE_URL = "https://site.example.com"
    settings.NEWSLETTER_HOURLY_LIMIT = 100
    SiteSettings(show_school=True).save()


@pytest.fixture
def queued():
    """Return a function that queues a newsletter for so many new people."""

    def run(count, **values):
        SubscriberFactory.create_batch(count)
        newsletter = NewsletterFactory(**values)
        queue(newsletter)
        newsletter.refresh_from_db()
        return newsletter

    return run


@pytest.fixture
def mail_server(monkeypatch):
    """Let some addresses cause an error. The key "*" is for every address."""
    errors, attempts = {}, []
    real = EmailBackend.send_messages

    def send(self, messages):
        address = messages[0].to[0]
        attempts.append(address)
        if error := errors.get(address) or errors.get("*"):
            raise error
        return real(self, messages)

    monkeypatch.setattr(EmailBackend, "send_messages", send)
    errors["attempts"] = attempts
    return errors


def get_statuses(newsletter):
    return list(newsletter.deliveries.order_by("pk").values_list("status", flat=True))


def let_an_hour_pass():
    for row in Delivery.objects.exclude(tried_at=None):
        Delivery.objects.filter(pk=row.pk).update(tried_at=row.tried_at - HOUR)


def refuse(address="x"):
    return SMTPRecipientsRefused({address: (550, b"no such user")})


# Who gets it


def test_only_confirmed_readers_of_the_language_get_it(mailoutbox):
    reader = SubscriberFactory()
    SubscriberFactory(language="en")
    SubscriberFactory(status="waiting")
    SubscriberFactory(status="unsubscribed")
    newsletter = NewsletterFactory()
    assert queue(newsletter) == 1
    assert not mailoutbox
    call_command("send_newsletters", stdout=StringIO())
    assert [email.to for email in mailoutbox] == [[reader.email]]
    newsletter.refresh_from_db()
    assert newsletter.status == Newsletter.Status.SENT
    assert newsletter.queued_at and newsletter.finished_at


def test_a_newsletter_is_queued_only_once(queued):
    newsletter = queued(2)
    for _ in range(2):
        with pytest.raises(CannotSend) as error:
            queue(newsletter)
        assert error.value.reason == "not_draft"
        send_waiting()
    assert Delivery.objects.count() == 2
    with pytest.raises(IntegrityError), transaction.atomic():
        Delivery.objects.create(newsletter=newsletter, subscriber=Subscriber.objects.first())


def test_without_readers_it_stays_a_draft():
    newsletter = NewsletterFactory(language="en")
    SubscriberFactory()
    with pytest.raises(CannotSend, match="nobody"):
        queue(newsletter)
    newsletter.refresh_from_db()
    assert newsletter.status == Newsletter.Status.DRAFT


def test_person_who_left_after_queueing_gets_nothing(queued, mailoutbox):
    newsletter = queued(4)
    left, changed, deleted, stays = Subscriber.objects.order_by("pk")
    Subscriber.objects.filter(pk=left.pk).update(status="unsubscribed")
    Subscriber.objects.filter(pk=changed.pk).update(language="en")
    deleted.delete()
    send_waiting()
    assert [email.to for email in mailoutbox] == [[stays.email]]
    assert get_statuses(newsletter) == [Status.SKIPPED] * 3 + [Status.SENT]


# The limits


def test_small_parts_and_the_hourly_limit(queued, mailoutbox, settings, monkeypatch):
    monkeypatch.setattr(sending, "BATCH_SIZE", 3)
    settings.NEWSLETTER_HOURLY_LIMIT = 5
    newsletter = queued(7)
    numbers = []
    for _ in range(3):
        send_waiting()
        numbers.append(len(mailoutbox))
    assert numbers == [3, 5, 5]
    newsletter.refresh_from_db()
    assert newsletter.status == Newsletter.Status.QUEUED
    let_an_hour_pass()
    send_waiting()
    newsletter.refresh_from_db()
    assert newsletter.status == Newsletter.Status.SENT
    addresses = [email.to[0] for email in mailoutbox]
    assert len(addresses) == len(set(addresses)) == 7


def test_refused_emails_count_for_the_hourly_limit(queued, mail_server, settings):
    settings.NEWSLETTER_HOURLY_LIMIT = 3
    queued(5)
    mail_server["*"] = refuse()
    send_waiting()
    send_waiting()
    assert len(mail_server["attempts"]) == 3


# Problems


def test_one_bad_address_does_not_stop_the_others(queued, mail_server, mailoutbox, caplog):
    newsletter = queued(4)
    bad = Subscriber.objects.order_by("pk")[1].email
    mail_server[bad] = refuse(bad)
    caplog.set_level(logging.DEBUG)
    send_waiting()
    assert len(mailoutbox) == 3
    # Not again before an hour, then two more tries.
    send_waiting()
    assert mail_server["attempts"].count(bad) == 1
    for _ in range(3):
        let_an_hour_pass()
        send_waiting()
    assert mail_server["attempts"].count(bad) == 3
    assert get_statuses(newsletter) == [Status.SENT, Status.FAILED, Status.SENT, Status.SENT]
    newsletter.refresh_from_db()
    assert newsletter.status == Newsletter.Status.SENT
    assert len(mailoutbox) == 3
    assert "@example.com" not in caplog.text


def test_run_that_dies_in_the_middle_sends_nothing_twice(queued, mail_server, mailoutbox):
    newsletter = queued(3)
    second = Subscriber.objects.order_by("pk")[1].email
    # As when the computer kills the process while the email is leaving.
    mail_server[second] = KeyboardInterrupt()
    with pytest.raises(KeyboardInterrupt):
        send_waiting()
    assert get_statuses(newsletter) == [Status.SENT, Status.SENDING, Status.WAITING]
    del mail_server[second]
    for _ in range(3):
        send_waiting()
        let_an_hour_pass()
    assert get_statuses(newsletter) == [Status.SENT, Status.UNCERTAIN, Status.SENT]
    assert mail_server["attempts"].count(second) == 1
    assert len(mailoutbox) == 2


@pytest.mark.parametrize("error", [SMTPServerDisconnected("gone"), TimeoutError()])
def test_broken_connection_stops_the_run_and_that_email_is_not_certain(
    queued, mail_server, mailoutbox, error
):
    newsletter = queued(3)
    mail_server["*"] = error
    result = send_waiting()
    assert type(error).__name__ in result.stopped
    assert get_statuses(newsletter) == [Status.UNCERTAIN, Status.WAITING, Status.WAITING]
    del mail_server["*"]
    send_waiting()
    assert len(mailoutbox) == 2
    assert len(set(mail_server["attempts"])) == 3


def test_when_the_mail_server_is_down_everyone_waits(queued, mailoutbox, monkeypatch):
    newsletter = queued(2)

    def fail(self):
        raise ConnectionRefusedError

    with monkeypatch.context() as patch:
        patch.setattr(EmailBackend, "open", fail)
        output = StringIO()
        call_command("send_newsletters", stdout=output)
    assert "Stopped early. The mail server does not answer" in output.getvalue()
    assert set(newsletter.deliveries.values_list("status", "tries")) == {(Status.WAITING, 0)}
    send_waiting()
    assert len(mailoutbox) == 2


def test_five_refusals_in_a_row_stop_the_run(queued, mail_server):
    newsletter = queued(8)
    mail_server["*"] = SMTPDataError(550, b"too many emails")
    assert "refuses every email" in send_waiting().stopped
    assert len(mail_server["attempts"]) == 5
    assert get_statuses(newsletter) == [Status.WAITING] * 8


# Two runs at the same time


@pytest.mark.django_db(transaction=True)
def test_second_run_at_the_same_moment_sends_nothing(mailoutbox):
    SubscriberFactory()
    queue(NewsletterFactory())
    other = connections.create_connection("default")
    try:
        with other.cursor() as cursor:
            cursor.execute("SELECT pg_advisory_lock(%s)", [sending.LOCK])
        output = StringIO()
        call_command("send_newsletters", stdout=output)
        assert "Another run is working now" in output.getvalue()
        assert not mailoutbox
        assert Delivery.objects.get().status == Status.WAITING
    finally:
        # The end of a process frees its lock, a few milliseconds later. This waits for it.
        other.close()
        with connection.cursor() as cursor:
            cursor.execute("SELECT pg_advisory_lock(%s)", [sending.LOCK])
            cursor.execute("SELECT pg_advisory_unlock(%s)", [sending.LOCK])
    send_waiting()
    assert len(mailoutbox) == 1
    # And this run gave its own lock back.
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT count(*) FROM pg_locks WHERE locktype = 'advisory' AND "
            "database = (SELECT oid FROM pg_database WHERE datname = current_database())"
        )
        assert cursor.fetchone()[0] == 0


# Trying again


def test_only_failed_emails_go_back_to_the_queue(queued, mailoutbox):
    newsletter = queued(5)
    rows = list(newsletter.deliveries.order_by("pk"))
    now = timezone.now()
    failed, left, sent, uncertain, skipped = rows
    for row, status in [
        (failed, Status.FAILED),
        (left, Status.FAILED),
        (sent, Status.SENT),
        (uncertain, Status.UNCERTAIN),
        (skipped, Status.SKIPPED),
    ]:
        Delivery.objects.filter(pk=row.pk).update(status=status, tries=3, tried_at=now)
    Subscriber.objects.filter(pk=left.subscriber_id).update(status="unsubscribed")
    Newsletter.objects.update(status="sent", finished_at=now)

    assert try_again(newsletter) == 1
    newsletter.refresh_from_db()
    assert newsletter.status == Newsletter.Status.QUEUED
    after = [Status.SKIPPED, Status.SENT, Status.UNCERTAIN, Status.SKIPPED]
    assert get_statuses(newsletter) == [Status.WAITING, *after]
    # The last try still counts, so it waits for its hour.
    send_waiting()
    assert not mailoutbox
    let_an_hour_pass()
    send_waiting()
    assert [email.to for email in mailoutbox] == [[failed.subscriber.email]]
    assert get_statuses(newsletter) == [Status.SENT, *after]
    newsletter.refresh_from_db()
    assert newsletter.status == Newsletter.Status.SENT


def test_trying_again_respects_the_hourly_limit(queued, mailoutbox, settings):
    settings.NEWSLETTER_HOURLY_LIMIT = 2
    newsletter = queued(5)
    old = timezone.now() - 2 * HOUR
    newsletter.deliveries.update(status=Status.FAILED, tried_at=old)
    try_again(newsletter)
    send_waiting()
    send_waiting()
    assert len(mailoutbox) == 2


def test_without_a_failed_email_nothing_changes(queued):
    newsletter = queued(1)
    send_waiting()
    assert try_again(newsletter) == 0
    newsletter.refresh_from_db()
    assert newsletter.status == Newsletter.Status.SENT


# The chosen lessons and episodes


@pytest.mark.parametrize(
    ("values", "language", "is_on"),
    [
        ({"status": "draft"}, "fa", True),
        ({"published_at": timezone.now() + timedelta(days=1)}, "fa", True),
        ({}, "en", True),
        ({}, "fa", False),
    ],
)
@pytest.mark.parametrize("name", ["lessons", "episodes"])
def test_hidden_item_stops_the_newsletter_and_is_named(name, values, language, is_on):
    SiteSettings(show_school=is_on).save()
    SubscriberFactory(language=language)
    factory = {"lessons": LessonFactory, "episodes": EpisodeFactory}[name]
    newsletter = NewsletterFactory(language=language)
    getattr(newsletter, name).add(factory(title_fa="پنهان", **values))
    if is_on:
        getattr(newsletter, name).add(factory(title_fa="آشکار", translated=True))
    with pytest.raises(CannotSend) as error:
        queue(newsletter)
    (problem,) = error.value.problems
    assert "پنهان" in str(problem)
    newsletter.refresh_from_db()
    assert newsletter.status == Newsletter.Status.DRAFT
    assert not Delivery.objects.exists()


def test_item_hidden_after_queueing_is_not_in_the_next_emails(mailoutbox, settings):
    settings.NEWSLETTER_HOURLY_LIMIT = 1
    SubscriberFactory.create_batch(3)
    newsletter = NewsletterFactory()
    lesson, episode = LessonFactory(title_fa="آموزشی"), EpisodeFactory(title_fa="شنیدنی")
    newsletter.lessons.add(lesson)
    newsletter.episodes.add(episode)
    queue(newsletter)

    send_waiting()
    lesson.status = "draft"
    lesson.save()
    let_an_hour_pass()
    send_waiting()
    SiteSettings(show_school=False).save()
    let_an_hour_pass()
    send_waiting()

    found = []
    for email in mailoutbox:
        for text in [email.body, email.alternatives[0][0]]:
            found.append(("آموزشی" in text, "شنیدنی" in text, "/school/" in text))
    assert found == [(True, True, True)] * 2 + [(False, True, True)] * 2 + [(False,) * 3] * 2


# The email


@pytest.mark.parametrize("language", ["fa", "en"])
def test_email_has_full_links_and_the_one_click_header(language, settings):
    person = SubscriberFactory(language=language)
    newsletter = NewsletterFactory(
        language=language, body_md=f"**Bold** [here](/{language}/contact/)\n\n- one\n- two"
    )
    newsletter.lessons.add(LessonFactory(translated=True, cover=image_file()))
    newsletter.episodes.add(EpisodeFactory(translated=True))
    email = build_newsletter(newsletter, person)
    url = f"https://site.example.com/{language}/newsletter/unsubscribe/{person.token}/"
    assert email.extra_headers == {
        "List-Unsubscribe": f"<{url}>",
        "List-Unsubscribe-Post": "List-Unsubscribe=One-Click",
    }
    (html, _kind) = email.alternatives[0]
    assert url in html and url in email.body
    links = re.findall(r'(?:href|src)="([^"]*)"', html)
    assert links and all(link.startswith("https://site.example.com/") for link in links)
    assert f'lang="{language}" dir="{"rtl" if language == "fa" else "ltr"}"' in html
    assert f"here (https://site.example.com/{language}/contact/)" in email.body
    assert "- one\n- two" in email.body
    assert "<" not in email.body
    # Styles are on the elements, because a mail program reads no style sheet.
    assert "class=" not in html and "<style" not in html

    (image,) = [link for link in links if link.endswith(".jpg")]
    path = settings.MEDIA_ROOT / image.split("/media/")[1]
    with Image.open(path) as picture:
        assert (picture.format, picture.size) == ("JPEG", (300, 224))


def test_missing_cover_does_not_stop_the_email():
    newsletter = NewsletterFactory()
    lesson = LessonFactory(cover=image_file())
    newsletter.lessons.add(lesson)
    lesson.cover.storage.delete(lesson.cover.name)
    html = build_newsletter(newsletter, SubscriberFactory()).alternatives[0][0]
    assert "<img" not in html
    assert lesson.title_fa in html


def test_transparent_webp_becomes_a_jpg_on_white(settings):
    file = BytesIO()
    Image.new("RGBA", (1600, 800), (0, 0, 0, 0)).save(file, "WEBP")
    lesson = LessonFactory(cover=ContentFile(file.getvalue(), name="cover.webp"))
    url = email_image(lesson.cover, (150, 112))
    with Image.open(settings.MEDIA_ROOT / url.split("/media/")[1]) as picture:
        assert picture.getpixel((5, 5)) == (255, 255, 255)


def test_text_is_safe_and_the_panel_warns_about_what_an_email_cannot_show():
    newsletter = NewsletterFactory(
        body_md='<script>x</script>\n\n# Title\n\n$x^2$\n\n<b onclick="x">b</b> [a](javascript:x)'
    )
    html, warnings = render_body(newsletter)
    for part in ["<script", "onclick", 'href="javascript', "class="]:
        assert part not in html
    assert len(warnings) == 1
    newsletter.body_md = "## Title\n\nText with [a link](https://example.com)"
    assert render_body(newsletter)[1] == []


def test_subject_with_a_line_break_adds_no_header():
    newsletter = NewsletterFactory(subject="One\nBcc: other@example.com")
    email = build_newsletter(newsletter, SubscriberFactory())
    assert email.subject == "One Bcc: other@example.com"
    email.message()


def test_test_email_and_web_page_have_no_link_of_a_reader(client, queued):
    newsletter = queued(2)
    tokens = list(Subscriber.objects.values_list("token", flat=True))
    email = build_test(newsletter, "fateme@example.com")
    assert not email.extra_headers
    page = client.get(f"/fa/newsletter/view/{newsletter.public_id}/")
    assert page.status_code == 200
    for text in [email.body, email.alternatives[0][0], page.content.decode()]:
        assert not any(token in text for token in tokens)
        assert "newsletter/unsubscribe/" not in text
    assert newsletter.subject in page.content.decode()
    assert "noindex" in page.content.decode()


def test_draft_and_the_other_language_are_not_on_the_web(client):
    newsletter = NewsletterFactory()
    assert client.get(f"/fa/newsletter/view/{newsletter.public_id}/").status_code == 404
    Newsletter.objects.update(status="sent")
    assert client.get(f"/fa/newsletter/view/{newsletter.public_id}/").status_code == 200
    assert client.get(f"/en/newsletter/view/{newsletter.public_id}/").status_code == 404


def test_command_deletes_old_addresses_and_old_tries():
    old = timezone.now() - timedelta(days=31)
    SubscriberFactory(status="waiting", requested_at=old)
    kept = SubscriberFactory(requested_at=old)
    FormTry.objects.create(form="newsletter", ip_hash="0" * 64, created_at=old)
    output = StringIO()
    call_command("send_newsletters", stdout=output)
    assert list(Subscriber.objects.all()) == [kept]
    assert not FormTry.objects.exists()
    assert "@" not in output.getvalue()
