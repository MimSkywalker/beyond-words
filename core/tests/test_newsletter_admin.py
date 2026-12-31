"""The newsletters and the subscribers in the panel."""

import csv
import re
from html import unescape
from io import StringIO

import pytest
from django.contrib.admin.models import LogEntry
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.mail.backends.locmem import EmailBackend
from django.urls import reverse

from core.models import Delivery, Newsletter, SiteSettings, Subscriber
from school.tests.factories import EpisodeFactory, LessonFactory
from tests.utils import fa

from .factories import NewsletterFactory, SubscriberFactory

pytestmark = pytest.mark.django_db

LIST = "/admin/core/newsletter/"
PEOPLE = "/admin/core/subscriber/"
YES = {"_form_submitted": "True"}


@pytest.fixture(autouse=True)
def site(db):
    SiteSettings(show_school=True, message_email="messages@example.com").save()


@pytest.fixture
def fateme(client):
    user = get_user_model().objects.create_superuser(
        "fateme",
        email="fateme@example.com",
        password="test",  # noqa: S106
    )
    client.force_login(user)
    return client


def read(response):
    return unescape(response.content.decode())


def url_of(newsletter, name=None):
    return f"{LIST}{newsletter.pk}/{f'{name}/' if name else 'change/'}"


def press(client, newsletter, name):
    """Confirm the dialog of a button, and return the next page with its message."""
    response = client.post(url_of(newsletter, name), YES)
    assert response.headers["HX-Redirect"] == url_of(newsletter)
    return read(client.get(url_of(newsletter)))


# Writing


def test_newsletter_is_written_in_the_panel(fateme):
    lesson, episode = LessonFactory(), EpisodeFactory()
    data = {
        "language": "fa",
        "subject": "تازه‌ها",
        "summary": "",
        "body_md": "متن ![[photo.png]]",
        "lessons": [lesson.pk],
        "episodes": [episode.pk],
        "_continue": "1",
    }
    page = read(fateme.post(f"{LIST}add/", data, follow=True))
    newsletter = Newsletter.objects.get()
    assert list(newsletter.lessons.all()) == [lesson]
    assert list(newsletter.episodes.all()) == [episode]
    assert "photo.png" in page
    assert f"/fa/newsletter/view/{newsletter.public_id}/" in page
    assert fateme.get(f"/fa/newsletter/view/{newsletter.public_id}/").status_code == 200


def test_english_newsletter_refuses_items_without_english(fateme):
    hidden = LessonFactory(title_fa="پنهان")
    data = {
        "language": "en",
        "subject": "News",
        "body_md": "Text",
        "lessons": [hidden.pk, LessonFactory(translated=True).pk],
    }
    form = fateme.post(f"{LIST}add/", data).context["adminform"].form
    assert list(form.errors) == ["lessons"]
    assert "پنهان" in form.errors["lessons"][0]
    assert not Newsletter.objects.exists()


# The test email


def test_test_goes_to_the_person_in_the_panel(fateme, mailoutbox):
    SubscriberFactory()
    newsletter = NewsletterFactory()
    dialog = read(fateme.get(url_of(newsletter, "send-test")))
    assert "fateme@example.com" in dialog
    assert not mailoutbox
    assert "fateme@example.com" in press(fateme, newsletter, "send-test")
    assert [email.to for email in mailoutbox] == [["fateme@example.com"]]
    newsletter.refresh_from_db()
    assert newsletter.status == Newsletter.Status.DRAFT
    assert not Delivery.objects.exists()

    get_user_model().objects.update(email="")
    press(fateme, newsletter, "send-test")
    assert mailoutbox[1].to == ["messages@example.com"]
    SiteSettings().save()
    error = fa("Write your email in your user account first. Nothing was sent.")
    assert error in press(fateme, newsletter, "send-test")
    assert len(mailoutbox) == 2


def test_problem_with_the_mail_server_is_a_message(fateme, monkeypatch):
    def fail(self, messages):
        raise OSError("secret detail")

    monkeypatch.setattr(EmailBackend, "send_messages", fail)
    page = press(fateme, NewsletterFactory(), "send-test")
    assert "OSError" in page and "secret detail" not in page


# Sending to all


def test_send_to_all_shows_the_number_and_asks_first(fateme, mailoutbox):
    SubscriberFactory.create_batch(3)
    SubscriberFactory(language="en")
    newsletter = NewsletterFactory()
    assert "send-to-all/" in read(fateme.get(url_of(newsletter)))
    dialog = read(fateme.get(url_of(newsletter, "send-to-all")))
    assert "۳ عضو" in dialog
    newsletter.refresh_from_db()
    assert newsletter.status == Newsletter.Status.DRAFT

    assert "۳ عضو" in press(fateme, newsletter, "send-to-all")
    newsletter.refresh_from_db()
    assert newsletter.status == Newsletter.Status.QUEUED
    # Only the command sends.
    assert not mailoutbox

    # A second click changes nothing, and nobody can change or delete it any more.
    refused = fa("This newsletter was already sent, so nothing was sent now.")
    assert refused in press(fateme, newsletter, "send-to-all")
    assert Delivery.objects.count() == 3
    page = read(fateme.get(url_of(newsletter)))
    assert "send-to-all/" not in page and "send-test/" not in page
    assert 'name="subject"' not in page
    fateme.post(url_of(newsletter), {"subject": "x", "language": "fa", "body_md": "x"})
    assert fateme.post(f"{LIST}{newsletter.pk}/delete/", {"post": "yes"}).status_code == 403
    data = {"action": "delete_selected", "_selected_action": [newsletter.pk], "post": "yes"}
    fateme.post(LIST, data)
    newsletter.refresh_from_db()
    assert newsletter.subject != "x"


def test_refused_newsletter_names_the_item(fateme):
    SubscriberFactory()
    newsletter = NewsletterFactory()
    newsletter.lessons.add(LessonFactory(title_fa="پیش‌نویس من", status="draft"))
    page = press(fateme, newsletter, "send-to-all")
    assert fa("Nothing was sent. Readers cannot open these items:") in page
    assert f"«پیش‌نویس من»: {fa('it is not published')}" in page


def test_newsletter_without_readers_is_refused(fateme):
    newsletter, text = (
        NewsletterFactory(),
        "Nothing was sent: this language has no confirmed subscriber.",
    )
    assert fa(text) in read(fateme.get(url_of(newsletter, "send-to-all")))
    assert fa(text) in press(fateme, newsletter, "send-to-all")


def test_failed_emails_have_a_button_to_try_again(fateme):
    people = SubscriberFactory.create_batch(3)
    newsletter = NewsletterFactory(status="sent")
    for person, status in zip(people, ["sent", "failed", "uncertain"], strict=True):
        Delivery.objects.create(newsletter=newsletter, subscriber=person, status=status)
    page = read(fateme.get(url_of(newsletter)))
    assert "try-again/" in page
    for status in ["sent", "failed", "uncertain"]:
        assert f"{Delivery.Status(status).label}: ۱" in page
    assert "۱" in read(fateme.get(url_of(newsletter, "try-again")))
    page = press(fateme, newsletter, "try-again")
    assert "try-again/" not in page
    statuses = newsletter.deliveries.order_by("pk").values_list("status", flat=True)
    assert list(statuses) == ["sent", "waiting", "uncertain"]


def test_buttons_are_only_for_people_who_can_change_newsletters(client):
    user = get_user_model().objects.create_user("helper", is_staff=True)
    user.user_permissions.add(Permission.objects.get(codename="view_newsletter"))
    client.force_login(user)
    SubscriberFactory()
    newsletter = NewsletterFactory()
    assert "send-to-all/" not in read(client.get(url_of(newsletter)))
    for name in ["send-test", "send-to-all", "try-again"]:
        assert client.post(url_of(newsletter, name), YES).status_code == 403
    assert client.get(f"{PEOPLE}export/").status_code == 403


# The subscribers


def test_subscribers_can_only_be_read_and_deleted(fateme):
    person = SubscriberFactory(confirm_token="secret-token")  # noqa: S106
    assert fateme.get(f"{PEOPLE}add/").status_code == 403
    for url in [PEOPLE, f"{PEOPLE}{person.pk}/change/"]:
        page = read(fateme.get(url))
        assert person.email in page
        assert person.token not in page and "secret-token" not in page
        assert 'name="email"' not in page
    Delivery.objects.create(newsletter=NewsletterFactory(), subscriber=person, status="sent")
    fateme.post(f"{PEOPLE}{person.pk}/delete/", {"post": "yes"})
    assert not Subscriber.objects.exists()
    # The number stays, and the address is nowhere.
    assert Delivery.objects.get().subscriber is None
    assert not LogEntry.objects.filter(object_repr__contains="@").exists()


def test_list_for_excel(fateme):
    SubscriberFactory(email="=1+1@example.com", language="en")
    SubscriberFactory(email="+x@example.com", status="unsubscribed")
    SubscriberFactory(email="normal@example.com")
    assert "export/" in read(fateme.get(PEOPLE))
    response = fateme.get(f"{PEOPLE}export/")
    assert response["Content-Type"] == "text/csv; charset=utf-8"
    assert "attachment" in response["Content-Disposition"]
    assert response.content.startswith(b"\xef\xbb\xbf")
    text = response.content.decode("utf-8-sig")
    head, *rows = csv.reader(StringIO(text))
    assert head[:3] == [fa("email"), fa("newsletter language"), fa("status")]
    assert [row[:3] for row in rows] == [
        ["normal@example.com", fa("Persian"), fa("Confirmed")],
        ["'+x@example.com", fa("Persian"), fa("Unsubscribed")],
        ["'=1+1@example.com", fa("English"), fa("Confirmed")],
    ]
    assert re.fullmatch(r"\d{4}-\d\d-\d\d \d\d:\d\d", rows[0][3])
    for person in Subscriber.objects.all():
        assert person.token not in text


def test_every_label_is_persian(fateme):
    newsletter = NewsletterFactory()
    person = SubscriberFactory()
    texts = []
    for url in [f"{LIST}add/", url_of(newsletter), f"{PEOPLE}{person.pk}/change/"]:
        form = fateme.get(url).context["adminform"]
        texts += [str(name) for name, _options in form.fieldsets if name]
        for field in form.form:
            texts += [str(field.label), str(field.help_text)]
    for name in ["send-test", "send-to-all", "try-again"]:
        dialog = read(fateme.get(url_of(newsletter, name))).replace("fateme@example.com", "")
        texts.append(re.sub(r"<[^>]+>|progress_activity|refresh", " ", dialog))
    for text in filter(None, texts):
        assert not re.search(r"[A-Za-z]{3,}", re.sub(r"Markdown", "", text)), text
    assert reverse("admin:core_newsletter_changelist") == LIST
