"""The email to Fateme after a message is saved."""

import logging
import re
import socket
from datetime import UTC, datetime
from smtplib import SMTPRecipientsRefused
from time import monotonic

import pytest
from django.core.mail.backends.locmem import EmailBackend

from contact.models import ContactMessage, Service
from contact.notification import build_email
from core.models import SiteSettings
from tests.utils import fa

from .factories import ContactMessageFactory, ServiceFactory

pytestmark = pytest.mark.django_db

PRIVATE = "private@example.com"
PUBLIC = "public@example.com"
VALID = {
    "name": "Sample Sender",
    "email": "sender@example.com",
    "phone": "+98 000",
    "subject": "other",
    "body": "First line\nSecond line",
}


@pytest.fixture(autouse=True)
def site(settings, db):
    settings.DEFAULT_FROM_EMAIL = "website@example.com"
    Service.objects.all().delete()
    SiteSettings(show_contact=True, email=PUBLIC, message_email=PRIVATE).save()


@pytest.fixture
def send(client):
    def run(language="fa", **changes):
        response = client.post(f"/{language}/contact/", VALID | changes)
        assert response.status_code == 302
        assert response.url == f"/{language}/contact/?sent=1#message"

    return run


def get_html(email):
    (content, kind) = email.alternatives[0]
    assert kind == "text/html"
    return content


@pytest.mark.parametrize(
    ("message_email", "email", "expected"),
    [(PRIVATE, PUBLIC, PRIVATE), (PRIVATE, "", PRIVATE), ("", PUBLIC, PUBLIC)],
)
def test_who_receives_the_email(send, mailoutbox, message_email, email, expected):
    SiteSettings(show_contact=True, email=email, message_email=message_email).save()
    send()
    (sent,) = mailoutbox
    assert (sent.to, sent.cc, sent.bcc) == ([expected], [], [])
    assert sent.from_email == "website@example.com"
    assert sent.reply_to == ["sender@example.com"]


def test_without_any_address_the_message_is_saved_with_a_warning(send, mailoutbox, caplog):
    SiteSettings(show_contact=True).save()
    send()
    assert mailoutbox == []
    message = ContactMessage.objects.get()
    assert f"No email was sent for contact message {message.pk}" in caplog.text
    assert_nothing_private(caplog)


def assert_nothing_private(caplog):
    logged = caplog.text + "".join(str(record.__dict__) for record in caplog.records)
    for text in [VALID["name"], VALID["email"], VALID["phone"], "Second line", PRIVATE, PUBLIC]:
        assert text not in logged


@pytest.mark.parametrize("language", ["fa", "en"])
def test_email_is_persian_from_both_pages(send, mailoutbox, language):
    service = ServiceFactory()
    send(language, subject=service.pk)
    (sent,) = mailoutbox
    assert sent.subject == "پیام تازه از Sample Sender: خدمت نمونه"
    page_language = fa("Persian" if language == "fa" else "English")
    for content in [sent.body, get_html(sent)]:
        for label in ["sender name", "sender email", "sender phone", "message text"]:
            assert fa(label) in content
        assert f"{fa('page language')}: {page_language}" in content
        assert "خدمت نمونه" in content
        assert "Sample Service" not in content
        assert "http://testserver/admin/" in content
        for value in [VALID["name"], VALID["email"], VALID["phone"]]:
            assert value in content
    assert "First line\nSecond line" in sent.body
    assert "First line<br>Second line" in get_html(sent)


def test_time_is_jalali_in_tehran_and_an_empty_phone_has_no_line():
    date = datetime(2026, 1, 1, 21, 5, tzinfo=UTC)
    message = ContactMessageFactory(phone="", created_at=date)
    email = build_email(message, PRIVATE, "http://testserver/admin/")
    for content in [email.body, get_html(email)]:
        assert "۱۲ دی ۱۴۰۴، ۰۰:۳۵" in content
        assert fa("sender phone") not in content


def test_line_breaks_cannot_add_a_header(send, mailoutbox):
    service = ServiceFactory(title_fa="خدمت\r\nBcc: a@example.com")
    send(name="Sample\r\nBcc: b@example.com\u2028x", subject=service.pk)
    (sent,) = mailoutbox
    assert sent.subject == "پیام تازه از Sample Bcc: b@example.com x: خدمت Bcc: a@example.com"
    raw = sent.message()
    assert raw["Bcc"] is None
    assert sent.recipients() == [PRIVATE]
    # No false line in the text either.
    assert not re.search(r"^Bcc", sent.body, re.MULTILINE)


def test_html_of_the_visitor_is_only_text(send, mailoutbox):
    code = '<img src=x onerror=alert(1)> & "quoted"'
    send(name="<b>Name</b>", body=code)
    (sent,) = mailoutbox
    html = get_html(sent)
    assert "<img" not in html and "<b>" not in html
    assert "&lt;img src=x onerror=alert(1)&gt; &amp; &quot;quoted&quot;" in html
    assert code in sent.body
    assert "<b>Name</b>" in sent.body


def test_email_and_phone_are_left_to_right_and_the_address_is_only_an_address(send, mailoutbox):
    send(email="a?bcc=b&c@example.com")
    (sent,) = mailoutbox
    assert sent.reply_to == ["a?bcc=b&c@example.com"]
    html = get_html(sent)
    assert '<a href="mailto:a%3Fbcc%3Db%26c@example.com" dir="ltr"' in html
    assert f'<span dir="ltr">{VALID["phone"]}</span>' in html


@pytest.mark.parametrize(
    ("body", "direction", "side"),
    [
        ("سلام، یک پرسش دارم.", "rtl", "right"),
        ("IPA چیست و چگونه خوانده می‌شود؟", "rtl", "right"),
        ("Hello, I have a question.", "ltr", "left"),
    ],
)
def test_message_has_the_direction_of_its_language(send, mailoutbox, body, direction, side):
    send(body=body)
    html = get_html(mailoutbox[0])
    cell = re.search(rf"<td ([^>]*)>{re.escape(body)}</td>", html)[1]
    assert f'dir="{direction}" align="{side}"' in cell
    assert f"text-align: {side};" in cell
    # The email itself is Persian, and an English name keeps its own order.
    assert '<html lang="fa" dir="rtl">' in html
    assert f'<strong dir="ltr">{VALID["name"]}</strong>' in html


def test_without_a_phone_number_there_is_no_empty_row(send, mailoutbox):
    send()
    send(phone="")
    rows = [get_html(email).count('<th scope="row"') for email in mailoutbox]
    assert rows == [4, 3]


def test_email_needs_nothing_from_another_place(send, mailoutbox):
    send()
    html = get_html(mailoutbox[0])
    assert not re.search(r"<(?:img|link|script|style|svg|iframe)|url\(|src=|@import|class=", html)
    colors = {color.upper() for color in re.findall(r"#[0-9a-fA-F]{3,8}\b", html)}
    assert colors <= {"#F0803C", "#F8F7F4", "#444441", "#FFFFFF", "#E4E5E2"}
    assert not re.search(r"rgb|hsl", html)


def test_link_to_the_panel_is_on_the_button_and_in_the_text(send, mailoutbox):
    send()
    (email,) = mailoutbox
    url = (
        f"http://testserver/admin/contact/contactmessage/{ContactMessage.objects.get().pk}/change/"
    )
    html = get_html(email)
    button = re.search(rf'<a href="{url}" style="([^"]*)" data-button>', html)[1]
    assert "color: #444441;" in button
    assert f">{url}</a>" in html
    assert url in email.body


def test_refused_form_and_hidden_field_send_nothing(client, mailoutbox):
    client.post("/fa/contact/", VALID | {"email": "wrong"})
    client.post("/fa/contact/", VALID | {"more_info": "x"})
    for _ in range(6):
        client.post("/fa/contact/", VALID)
    assert len(mailoutbox) == 5


# Problems with the mail server


def assert_saved_and_logged(caplog, error):
    message = ContactMessage.objects.get()
    problems = [record for record in caplog.records if record.levelno >= logging.WARNING]
    assert [record.getMessage() for record in problems] == [
        f"The email for contact message {message.pk} could not be sent ({error})."
    ]
    assert problems[0].exc_info is None
    assert_nothing_private(caplog)


def test_refused_address_is_not_in_the_log(send, monkeypatch, caplog):
    def fail(self, messages):
        raise SMTPRecipientsRefused({PRIVATE: (550, b"no such user " + VALID["email"].encode())})

    monkeypatch.setattr(EmailBackend, "send_messages", fail)
    caplog.set_level(logging.DEBUG)
    send()
    assert_saved_and_logged(caplog, "SMTPRecipientsRefused")


@pytest.fixture
def mail_port(settings):
    """A port of this computer that the real mail code uses. Nobody listens on it yet."""
    with socket.create_server(("127.0.0.1", 0)) as server:
        settings.EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"
        settings.EMAIL_HOST, settings.EMAIL_PORT = server.getsockname()
        settings.EMAIL_HOST_USER = settings.EMAIL_HOST_PASSWORD = ""
        settings.EMAIL_USE_TLS = settings.EMAIL_USE_SSL = False
        settings.EMAIL_TIMEOUT = 1
        yield server


def test_closed_mail_server(send, mail_port, caplog):
    mail_port.close()
    send()
    assert_saved_and_logged(caplog, "ConnectionRefusedError")


def test_mail_server_that_never_answers(send, mail_port, caplog):
    start = monotonic()
    send()
    assert 1 <= monotonic() - start < 5
    # Python has two names for this timeout. Usually it waits for the greeting of the server. On a
    # busy computer the time can be over while the connection is still opening.
    is_opening = "(TimeoutError)" in caplog.text
    assert_saved_and_logged(caplog, "TimeoutError" if is_opening else "SMTPServerDisconnected")
