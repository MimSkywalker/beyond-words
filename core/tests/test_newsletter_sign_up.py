"""Signing up for the newsletter in two steps, and leaving it."""

import logging
import re
from datetime import timedelta
from html import unescape

import pytest
from django.core.mail.backends.locmem import EmailBackend
from django.test import Client
from django.utils import timezone

from core.models import FormTry, SiteSettings, Subscriber
from core.newsletter.subscribers import delete_unconfirmed
from tests.utils import fa

from .factories import SubscriberFactory

pytestmark = pytest.mark.django_db

LANGUAGES = ["fa", "en"]
ADDRESS = "sara@example.com"
IP = "192.0.2.77"
Status = Subscriber.Status


@pytest.fixture(autouse=True)
def site(settings, db):
    settings.SITE_URL = "https://site.example.com"
    SiteSettings(show_school=True).save()


@pytest.fixture
def sign_up(client):
    def run(address=ADDRESS, language="fa", ip=IP, **data):
        data = {"email": address, "more_info": ""} | data
        return client.post(f"/{language}/newsletter/", data, REMOTE_ADDR=ip)

    return run


def read(response):
    return unescape(response.content.decode())


def text(message, language):
    return fa(message) if language == "fa" else message


def get_link(email, name):
    """Return the path of a link that is in both parts of the email, with our own domain."""
    (html, _kind) = email.alternatives[0]
    found = re.search(rf"https://site\.example\.com(/\w\w/newsletter/{name}/[\w-]+/)", email.body)
    assert found[0] in unescape(html)
    return found[1]


def forget_wait():
    Subscriber.objects.update(last_email_at=timezone.now() - timedelta(minutes=11))


# The two steps


@pytest.mark.parametrize("language", LANGUAGES)
def test_the_whole_way_from_the_homepage_to_unsubscribing(client, mailoutbox, language):
    page = read(client.get(f"/{language}/"))
    assert f'<form method="post" action="/{language}/newsletter/"' in page
    response = client.post(f"/{language}/newsletter/", {"email": " Sara@Example.com "})
    assert response.url == f"/{language}/newsletter/check-email/"
    page = read(client.get(response.url))
    assert text("Confirm your email", language) in page
    assert "Sara@Example.com" in page

    subscriber = Subscriber.objects.get()
    assert (subscriber.email, subscriber.language) == (ADDRESS, language)
    assert subscriber.status == Status.WAITING
    (email,) = mailoutbox
    assert email.to == [ADDRESS]
    assert email.subject == text("Confirm your subscription", language)
    link = get_link(email, "confirm")
    assert link.startswith(f"/{language}/")

    # Mail programs open links by themselves, so this changes nothing.
    for _ in range(2):
        response = client.get(link)
        assert text("Confirm subscription", language) in read(response)
    subscriber.refresh_from_db()
    assert subscriber.status == Status.WAITING

    # A second click shows the same.
    for _ in range(2):
        response = client.post(link)
        assert response.status_code == 200
        assert text("Your subscription is confirmed", language) in read(response)
        subscriber.refresh_from_db()
        assert subscriber.status == Status.CONFIRMED
    assert subscriber.confirmed_at

    leave = f"/{language}/newsletter/unsubscribe/{subscriber.token}/"
    assert text("Unsubscribe", language) in read(client.get(leave))
    subscriber.refresh_from_db()
    assert subscriber.status == Status.CONFIRMED
    for _ in range(2):
        response = client.post(leave)
        assert response.status_code == 200
        assert text("You have been unsubscribed", language) in read(response)
    subscriber.refresh_from_db()
    assert subscriber.status == Status.UNSUBSCRIBED

    # The old email cannot undo it.
    assert client.post(link).status_code == 404
    subscriber.refresh_from_db()
    assert subscriber.status == Status.UNSUBSCRIBED


def test_mail_service_can_unsubscribe_with_one_request():
    """RFC 8058: no cookie, no CSRF token, and an answer without a redirect."""
    subscriber = SubscriberFactory()
    url = f"/en/newsletter/unsubscribe/{subscriber.token}/"
    service = Client(enforce_csrf_checks=True)
    assert service.get(url).status_code == 200
    subscriber.refresh_from_db()
    assert subscriber.status == Status.CONFIRMED

    service = Client(enforce_csrf_checks=True)
    response = service.post(url, {"List-Unsubscribe": "One-Click"})
    assert response.status_code == 200
    assert not response.cookies
    subscriber.refresh_from_db()
    assert subscriber.status == Status.UNSUBSCRIBED


def test_other_forms_are_protected_against_other_sites():
    subscriber = SubscriberFactory(status=Status.WAITING, confirm_token="token")  # noqa: S106
    client = Client(enforce_csrf_checks=True)
    assert client.post("/fa/newsletter/", {"email": ADDRESS}).status_code == 403
    assert client.post("/fa/newsletter/confirm/token/").status_code == 403
    subscriber.refresh_from_db()
    assert subscriber.status == Status.WAITING


@pytest.mark.parametrize("language", LANGUAGES)
@pytest.mark.parametrize("name", ["confirm", "unsubscribe"])
def test_unknown_link(client, language, name):
    for ask in [client.get, client.post]:
        response = ask(f"/{language}/newsletter/{name}/unknown/")
        assert response.status_code == 404
        assert text("This link is not valid", language) in read(response)


def test_confirmation_link_works_for_seven_days(client, sign_up, mailoutbox):
    sign_up()
    link = get_link(mailoutbox[0], "confirm")
    Subscriber.objects.update(requested_at=timezone.now() - timedelta(days=7, minutes=1))
    assert client.get(link).status_code == client.post(link).status_code == 404
    assert Subscriber.objects.get().status == Status.WAITING
    # A new request makes a new link.
    forget_wait()
    sign_up()
    new_link = get_link(mailoutbox[1], "confirm")
    assert new_link != link
    assert client.post(new_link).status_code == 200


def test_earlier_email_still_works_after_a_second_request(client, sign_up, mailoutbox):
    sign_up()
    forget_wait()
    sign_up()
    assert get_link(mailoutbox[0], "confirm") == get_link(mailoutbox[1], "confirm")


def test_person_who_left_can_come_back_in_the_other_language(client, sign_up, mailoutbox):
    subscriber = SubscriberFactory(email=ADDRESS, status=Status.UNSUBSCRIBED)
    sign_up(language="en")
    subscriber.refresh_from_db()
    # Not before the confirmation.
    assert subscriber.status == Status.UNSUBSCRIBED
    client.post(get_link(mailoutbox[0], "confirm"))
    subscriber.refresh_from_db()
    assert (subscriber.status, subscriber.language) == (Status.CONFIRMED, "en")
    assert subscriber.unsubscribed_at is None


# What a visitor can learn


@pytest.mark.parametrize("status", [None, *Status])
def test_every_address_gets_the_same_answer_and_one_email(client, sign_up, mailoutbox, status):
    if status:
        SubscriberFactory(email=ADDRESS, status=status)
    response = sign_up(ADDRESS.upper())
    assert (response.status_code, response.url) == (302, "/fa/newsletter/check-email/")
    page = read(client.get(response.url))
    assert fa("Confirm your email") in page
    assert [email.to for email in mailoutbox] == [[ADDRESS]]
    assert Subscriber.objects.count() == 1
    # Only the owner of the inbox sees the difference.
    is_known = mailoutbox[0].subject == fa("You are already subscribed")
    assert is_known == (status == Status.CONFIRMED)
    # The wait between two emails is also the same.
    assert sign_up().status_code == 302
    assert len(mailoutbox) == 1


@pytest.mark.parametrize("language", LANGUAGES)
def test_form_never_changes_a_confirmed_subscriber(client, sign_up, mailoutbox, language):
    other = "en" if language == "fa" else "fa"
    subscriber = SubscriberFactory(email=ADDRESS, language=other)
    sign_up(language=language)
    subscriber.refresh_from_db()
    assert (subscriber.status, subscriber.language) == (Status.CONFIRMED, other)
    # The email explains how to change the language.
    body = mailoutbox[0].body
    names = {"fa": "Persian", "en": "English"}
    assert text(names[other], language) in body
    assert text(names[language], language) in body
    assert f"https://site.example.com/{language}/newsletter/\n" in body
    link = get_link(mailoutbox[0], "unsubscribe")
    assert link == f"/{language}/newsletter/unsubscribe/{subscriber.token}/"


def test_address_is_not_in_a_link_or_readable_by_scripts(client, sign_up):
    response = sign_up()
    assert ADDRESS not in response.url
    cookie = response.cookies["newsletter_address"]
    assert ADDRESS not in cookie.value
    assert cookie["httponly"] and cookie["path"] == response.url
    # The page also works later, or with a changed cookie.
    client.cookies["newsletter_address"] = "changed"
    assert fa("We sent a confirmation link to your email address.") in read(
        client.get(response.url)
    )


@pytest.mark.parametrize("status", [Status.WAITING, Status.CONFIRMED])
def test_failed_email_looks_the_same_and_can_be_tried_again_at_once(
    sign_up, mailoutbox, monkeypatch, caplog, status
):
    SubscriberFactory(email=ADDRESS, status=status)
    caplog.set_level(logging.DEBUG)

    def fail(self, messages):
        raise OSError(f"no way to {ADDRESS}")

    with monkeypatch.context() as patch:
        patch.setattr(EmailBackend, "send_messages", fail)
        assert sign_up().url == "/fa/newsletter/check-email/"
    assert "OSError" in caplog.text
    assert ADDRESS not in caplog.text
    assert Subscriber.objects.get().last_email_at is None
    sign_up()
    assert len(mailoutbox) == 1


# The form


@pytest.mark.parametrize("language", LANGUAGES)
@pytest.mark.parametrize(
    ("address", "error"),
    [
        ("", "Please enter your email address."),
        ("wrong", "This email address is not valid. Please check it."),
        ("a" * 260 + "@example.com", "This email address is not valid. Please check it."),
    ],
)
def test_wrong_address_shows_its_error(sign_up, mailoutbox, language, address, error):
    response = sign_up(address, language)
    page = read(response)
    assert response.status_code == 200
    assert f'<p id="id_email_error" class="min-w-0">{text(error, language)}</p>' in page
    field = re.search(r'<input[^>]*id="id_email"[^>]*>', page)[0]
    assert f'value="{address}"' in field if address else "value" not in field
    assert "autofocus" in field
    assert not mailoutbox and not Subscriber.objects.exists()


def test_hidden_field_looks_like_a_success_and_does_nothing(sign_up, mailoutbox, caplog):
    for address in [ADDRESS, "wrong"]:
        assert sign_up(address, more_info="x").url == "/fa/newsletter/check-email/"
    assert not mailoutbox and not Subscriber.objects.exists() and not FormTry.objects.exists()
    assert ADDRESS not in caplog.text


@pytest.mark.parametrize("language", LANGUAGES)
def test_sixth_try_in_an_hour_is_refused(sign_up, mailoutbox, language):
    addresses = [f"person{number}@example.com" for number in range(6)]
    codes = [sign_up(address, language).status_code for address in addresses[:5]]
    assert codes == [302] * 5
    response = sign_up(addresses[5], language)
    assert response.status_code == 429
    assert text("Too many tries. Please try again in an hour.", language) in read(response)
    assert addresses[5] in read(response)
    assert len(mailoutbox) == 5
    assert sign_up(ip="192.0.2.78").status_code == 302


def test_only_a_code_of_the_visitor_address_is_stored(sign_up):
    sign_up()
    assert re.fullmatch(r"[0-9a-f]{64}", FormTry.objects.get().ip_hash)


# Pages and old rows


def test_pages_are_not_for_search_engines(client):
    subscriber = SubscriberFactory(confirm_token="open")  # noqa: S106
    paths = ["", "check-email/", "confirm/open/", f"unsubscribe/{subscriber.token}/", "confirm/x/"]
    for path in paths:
        page = read(client.get(f"/fa/newsletter/{path}"))
        assert '<meta name="robots" content="noindex">' in page, path
    assert "newsletter" not in read(client.get("/sitemap.xml"))


def test_button_after_the_confirmation_never_leads_to_a_404(client):
    SubscriberFactory(confirm_token="open")  # noqa: S106
    url = "/en/newsletter/confirm/open/"
    assert 'href="/en/school/" class="button' in read(client.post(url))
    SiteSettings(show_school=False).save()
    page = read(client.post(url))
    assert "/school/" not in page
    assert 'href="/en/" class="button' in page


def test_addresses_that_nobody_confirmed_are_deleted_after_thirty_days():
    now = timezone.now()
    for status in Status:
        SubscriberFactory(status=status, requested_at=now - timedelta(days=31))
    kept = SubscriberFactory(status=Status.WAITING, requested_at=now - timedelta(days=29))
    # Signed up long ago, but asked again yesterday.
    again = SubscriberFactory(
        status=Status.WAITING,
        created_at=now - timedelta(days=90),
        requested_at=now - timedelta(days=1),
    )
    assert delete_unconfirmed() == 1
    waiting = Subscriber.objects.filter(status=Status.WAITING)
    assert set(waiting) == {kept, again}
    assert Subscriber.objects.count() == 4
