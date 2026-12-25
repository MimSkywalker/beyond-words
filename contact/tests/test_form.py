"""Sending a message: errors, the hidden field, the limit, and the address of the visitor."""

import logging
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from html import unescape
from time import monotonic, sleep

import pytest
from django.db import connection, connections, transaction
from django.test import Client, RequestFactory
from django.utils import timezone

from contact.client_ip import get_client_ip, hash_ip, parse_ip
from contact.limit import lock_key
from contact.models import ContactMessage, Service
from core.models import SiteSettings
from tests.utils import fa

from .factories import ContactMessageFactory, ServiceFactory

pytestmark = pytest.mark.django_db

LANGUAGES = ["fa", "en"]
IP = "192.0.2.77"
VALID = {
    "name": "Sample Sender",
    "email": "sender@example.com",
    "phone": "",
    "subject": "other",
    "body": "First line\r\nSecond line",
    "more_info": "",
}


@pytest.fixture(autouse=True)
def contact_page(db):
    Service.objects.all().delete()
    SiteSettings(show_contact=True).save()


@pytest.fixture
def send(client):
    def run(language="fa", ip=IP, headers=None, **changes):
        url = f"/{language}/contact/"
        return client.post(url, VALID | changes, REMOTE_ADDR=ip, headers=headers)

    return run


def read(response):
    return unescape(response.content.decode())


def text(message, language):
    return fa(message) if language == "fa" else message


def get_error(page, name):
    found = re.search(rf'<p id="id_{name}_error"[^>]*>(.*?)</p>', page)
    return found and found[1]


def get_field(page, name):
    return re.search(rf'<(?:input|select|textarea)[^>]* id="id_{name}"[^>]*>', page)[0]


# A valid form


@pytest.mark.parametrize("language", LANGUAGES)
def test_valid_message_is_saved_and_a_refresh_does_not_send_it_again(client, send, language):
    service = ServiceFactory()
    response = send(language, subject=service.pk, name="  نمونه ", phone="+98 000")
    assert response.status_code == 302
    assert response.url == f"/{language}/contact/?sent=1#message"

    message = ContactMessage.objects.get()
    assert (message.name, message.email, message.phone) == ("نمونه", VALID["email"], "+98 000")
    assert message.body == "First line\nSecond line"
    assert message.language == language
    assert message.service == service
    # Persian from the English page too.
    assert message.subject == "خدمت نمونه"
    assert message.is_read is False

    for _ in range(2):
        page = read(client.get(response.url))
        assert text("Your message has been sent", language) in page
        assert "<form" not in page
    assert ContactMessage.objects.count() == 1


@pytest.mark.parametrize("language", LANGUAGES)
def test_other_subject_is_saved_in_persian(send, language):
    send(language)
    message = ContactMessage.objects.get()
    assert (message.service, message.subject) == (None, fa("Other subject"))


def test_form_is_protected_against_other_sites():
    response = Client(enforce_csrf_checks=True).post("/fa/contact/", VALID)
    assert response.status_code == 403
    assert not ContactMessage.objects.exists()


# Errors


@pytest.mark.parametrize("language", LANGUAGES)
def test_empty_form_shows_every_error_and_goes_to_the_first(client, language):
    response = client.post(f"/{language}/contact/", {})
    page = read(response)
    assert response.status_code == 200
    summary = "Your message was not sent. Please correct the marked fields."
    assert re.search(rf'role="alert">{text(summary, language)}<', page)
    errors = {
        "name": "Please enter your name.",
        "email": "Please enter your email address.",
        "subject": "Please select a subject.",
        "body": "Please write your message.",
    }
    for name, error in errors.items():
        assert get_error(page, name) == text(error, language)
        assert 'aria-invalid="true"' in get_field(page, name)
        assert f'aria-describedby="id_{name}_error"' in get_field(page, name)
    assert get_error(page, "phone") is None
    assert "autofocus" in get_field(page, "name")
    assert page.count("autofocus") == 1
    assert not ContactMessage.objects.exists()


@pytest.mark.parametrize("language", LANGUAGES)
def test_wrong_email_keeps_what_the_visitor_wrote(send, language):
    service = ServiceFactory()
    response = send(language, email="wrong", subject=service.pk, phone="000", body='A "text" <b>')
    page = read(response)
    error = "This email address is not valid. Please check it."
    assert get_error(page, "email") == text(error, language)
    assert "autofocus" in get_field(page, "email")
    assert 'value="Sample Sender"' in get_field(page, "name")
    assert 'value="wrong"' in get_field(page, "email")
    assert 'value="000"' in get_field(page, "phone")
    assert f'<option value="{service.pk}" selected>' in page
    assert "A &quot;text&quot; &lt;b&gt;" in response.content.decode()
    assert not ContactMessage.objects.exists()


@pytest.mark.parametrize(
    ("language", "number"), [("fa", str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")), ("en", {})]
)
@pytest.mark.parametrize(("name", "limit"), [("name", 100), ("phone", 30), ("body", 5000)])
def test_too_long_text_is_an_error_that_names_the_limit(send, language, number, name, limit):
    page = read(send(language, **{name: "a" * (limit + 1)}))
    error = text("This text is too long. The limit is %(limit)s characters.", language)
    assert get_error(page, name) == error % {"limit": str(limit).translate(number)}
    assert send(language, **{name: "a" * limit}).status_code == 302


def test_too_long_email_has_the_same_error(send):
    page = read(send("en", email="a" * 60 + "@" + ("b" * 60 + ".") * 4 + "com"))
    assert get_error(page, "email") == "This text is too long. The limit is 254 characters."


def test_new_lines_count_once_and_the_browser_never_cuts_the_text(client, send):
    assert send(body="\r\n".join(["a"] * 2500)).status_code == 302
    assert "maxlength" not in get_field(read(client.get("/fa/contact/")), "body")


@pytest.mark.parametrize("subject", ["", "999999", "x"])
def test_unknown_or_deleted_subject_is_an_error(send, subject):
    page = read(send("en", subject=subject))
    assert get_error(page, "subject") == "Please select a subject."
    assert "Second line" in page


def test_service_that_is_hidden_in_english_cannot_be_sent_from_there(send):
    service = ServiceFactory(title_en="")
    assert send("en", subject=service.pk).status_code == 200
    assert send("fa", subject=service.pk).status_code == 302


def test_service_deleted_after_the_check_does_not_lose_the_message(send, monkeypatch):
    service = ServiceFactory()

    def delete_first(ip):
        Service.objects.all().delete()
        return hash_ip(ip)

    monkeypatch.setattr("contact.views.hash_ip", delete_first)
    assert send(subject=service.pk).status_code == 302
    message = ContactMessage.objects.get()
    assert (message.service, message.subject) == (None, "خدمت نمونه")


# The hidden field


@pytest.mark.parametrize("language", LANGUAGES)
def test_filled_hidden_field_looks_like_a_success_and_saves_nothing(send, language, caplog):
    real = send(language)
    ContactMessage.objects.all().delete()
    caplog.clear()
    fake = send(language, more_info="https://example.com")
    assert (fake.status_code, fake.url) == (real.status_code, real.url)
    # The same for a form that is also wrong.
    assert send(language, more_info="x", email="wrong").url == real.url
    assert not ContactMessage.objects.exists()
    assert len(caplog.records) == 2
    for private in [IP, VALID["name"], VALID["email"], "Second line", "https://example.com"]:
        assert private not in caplog.text


def test_hidden_field_is_away_from_people(client):
    page = read(client.get("/fa/contact/"))
    box = re.search(r'<div class="sr-only" aria-hidden="true">(.*?)</div>', page, re.DOTALL)[1]
    assert 'name="more_info"' in box
    assert 'tabindex="-1"' in box
    assert 'autocomplete="off"' in box


# The limit


@pytest.mark.parametrize("language", LANGUAGES)
def test_sixth_message_in_an_hour_is_refused_and_the_text_is_kept(send, language):
    assert [send(language).status_code for _ in range(5)] == [302] * 5
    response = send(language)
    page = read(response)
    assert response.status_code == 429
    limit = text("Too many messages. Please try again in an hour.", language)
    assert re.search(rf'role="alert"[^>]*>{limit}<', page)
    assert "Second line" in page
    assert 'value="sender@example.com"' in page
    assert text("Please correct the marked fields.", language) not in page
    assert ContactMessage.objects.count() == 5

    # Another visitor can still write.
    assert send(language, ip="192.0.2.78").status_code == 302


def test_after_an_hour_a_message_is_accepted_again(send):
    for _ in range(5):
        send()
    ContactMessage.objects.update(created_at=timezone.now() - timedelta(minutes=59))
    assert send().status_code == 429
    oldest = ContactMessage.objects.last()
    oldest.created_at = timezone.now() - timedelta(minutes=61)
    oldest.save()
    assert send().status_code == 302
    assert send().status_code == 429


def test_wrong_and_hidden_field_messages_do_not_count(send):
    for _ in range(6):
        send(email="wrong")
        send(more_info="x")
    assert send().status_code == 302


def wait_until(condition):
    end = monotonic() + 20
    while not condition():
        assert monotonic() < end, "Waited too long."
        sleep(0.02)


def send_in_thread(ip):
    """Send with a database connection of its own, as another process of the server does."""
    try:
        return Client().post("/fa/contact/", VALID, REMOTE_ADDR=ip).status_code
    finally:
        connections.close_all()


def count_waiting():
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT count(*) FROM pg_locks WHERE locktype = 'advisory' AND NOT granted AND "
            "database = (SELECT oid FROM pg_database WHERE datname = current_database())"
        )
        return cursor.fetchone()[0]


@pytest.mark.django_db(transaction=True)
def test_two_messages_at_the_same_moment_cannot_pass_the_limit():
    ip_hash = hash_ip(parse_ip(IP))
    ContactMessageFactory.create_batch(4, ip_hash=ip_hash)
    with ThreadPoolExecutor(3) as pool:
        with transaction.atomic():
            # Hold the lock until both are really inside, then let them go together.
            with connection.cursor() as cursor:
                cursor.execute("SELECT pg_advisory_xact_lock(%s)", [lock_key(ip_hash)])
            both = [pool.submit(send_in_thread, IP) for _ in range(2)]
            wait_until(lambda: count_waiting() == 2)
            # A visitor with another address does not wait for them.
            assert pool.submit(send_in_thread, "192.0.2.78").result(timeout=20) == 302
        assert sorted(future.result(timeout=20) for future in both) == [302, 429]
    assert ContactMessage.objects.filter(ip_hash=ip_hash).count() == 5


# The address of the visitor


def test_address_is_never_saved_or_logged(send, caplog):
    caplog.set_level(logging.DEBUG)
    for _ in range(6):
        send(headers={"x-forwarded-for": "198.51.100.9"})
    send(email="wrong")
    send(more_info="x")
    with connection.cursor() as cursor:
        cursor.execute(f"SELECT * FROM {ContactMessage._meta.db_table}")  # noqa: S608
        saved = str(cursor.fetchall())
    assert ContactMessage.objects.count() == 5
    for address in [IP, "198.51.100.9"]:
        assert address not in saved
        assert address not in caplog.text
        # Not in the values that a log handler can add either.
        assert not any(address in str(record.args) for record in caplog.records)
    assert re.fullmatch(r"[0-9a-f]{64}", ContactMessage.objects.first().ip_hash)


def test_code_depends_on_the_secret_key(settings):
    before = hash_ip(parse_ip(IP))
    assert hash_ip(parse_ip(IP)) == before
    settings.SECRET_KEY = "another key"  # noqa: S105
    assert hash_ip(parse_ip(IP)) != before


@pytest.mark.parametrize(
    ("first", "second", "is_same"),
    [
        ("2001:db8:1:2::1", "2001:db8:1:2:ffff::9", True),
        ("2001:db8:1:2::1", "2001:db8:1:3::1", False),
        ("192.0.2.1", "::ffff:192.0.2.1", True),
        ("192.0.2.1", "192.0.2.2", False),
    ],
)
def test_which_addresses_are_one_visitor(first, second, is_same):
    assert (hash_ip(parse_ip(first)) == hash_ip(parse_ip(second))) == is_same


@pytest.mark.parametrize(
    ("proxies", "forwarded", "expected"),
    [
        # Not trusted by default.
        (0, "198.51.100.1", IP),
        (0, None, IP),
        # The visitor wrote the left part, and our proxy added the last address.
        (1, "198.51.100.1", "198.51.100.1"),
        (1, "203.0.113.5, 198.51.100.1", "198.51.100.1"),
        (2, "203.0.113.5, 198.51.100.1, 192.0.2.10", "198.51.100.1"),
        # Missing, too short or not an address.
        (1, None, IP),
        (2, "198.51.100.1", IP),
        (1, "198.51.100.1, unknown", IP),
    ],
)
def test_address_behind_proxies(settings, proxies, forwarded, expected):
    settings.TRUSTED_PROXY_COUNT = proxies
    headers = {"x-forwarded-for": forwarded} if forwarded else {}
    request = RequestFactory().post("/", REMOTE_ADDR=IP, headers=headers)
    assert str(get_client_ip(request)) == expected


def test_changing_the_header_does_not_avoid_the_limit(send):
    codes = [
        send(headers={"x-forwarded-for": f"198.51.100.{number}"}).status_code for number in range(6)
    ]
    assert codes == [302] * 5 + [429]


def test_message_without_an_address_is_saved_with_a_warning(send, caplog):
    assert [send(ip="").status_code for _ in range(6)] == [302] * 6
    assert ContactMessage.objects.filter(ip_hash="").count() == 6
    assert "no visitor address" in caplog.text
    assert VALID["email"] not in caplog.text
