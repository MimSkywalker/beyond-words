"""The contact form in a real browser, without JavaScript.

The tests find everything by its role and name, so a new look of the page does not break them.
"""

import pytest
from django.urls import reverse
from django.utils.translation import gettext, override
from playwright.sync_api import expect

from contact.models import ContactMessage, Service
from contact.tests.utils import restore_default_services
from core.models import SiteSettings

pytestmark = pytest.mark.e2e

VALUES = {
    "Full name": "Sample Visitor",
    "Email address": "visitor@example.com",
    "Phone number": "+98 000 000 0000",
    "Message": "First line\nSecond line",
}


@pytest.fixture(params=[False], ids=["no-js"])
def javascript(request):
    return request.param


@pytest.fixture
def browser_context_args(browser_context_args, javascript):
    return {**browser_context_args, "java_script_enabled": javascript}


@pytest.fixture(params=["fa", "en"])
def language(request):
    with override(request.param):
        yield request.param


@pytest.fixture
def form(page, live_server, language, width):
    """Open the contact page in one language and one width."""
    restore_default_services()
    SiteSettings(show_contact=True, message_email="messages@example.com").save()
    page.goto(live_server.url + reverse("contact:index"), wait_until="networkidle")
    return ContactPage(page, width)


class ContactPage:
    def __init__(self, page, width):
        self.page = page
        self.width = width

    def text_field(self, label):
        return self.page.get_by_role("textbox", name=gettext(label))

    @property
    def subject(self):
        return self.page.get_by_role("combobox", name=gettext("Subject"))

    def fill(self, **changes):
        for label, value in (VALUES | changes).items():
            self.text_field(label).fill(value)
        self.subject.select_option(label=Service.objects.first().title)

    def send(self):
        """Press the button and return the answer to the form itself, not to a redirect."""
        with self.page.expect_response(lambda answer: answer.request.method == "POST") as answer:
            self.page.get_by_role("button", name=gettext("Send message")).click()
        return answer.value

    def assert_keeps(self, **changes):
        for label, value in (VALUES | changes).items():
            expect(self.text_field(label)).to_have_value(value)
        expect(self.subject).to_have_value(str(Service.objects.first().pk))

    def assert_errors(self, errors):
        """Check the errors of all fields. A screen reader reads each one with its field."""
        fields = {label: self.text_field(label) for label in VALUES} | {"Subject": self.subject}
        for label, field in fields.items():
            expected = gettext(errors[label]) if label in errors else ""
            expect(field).to_have_accessible_description(expected)
            if expected:
                expect(self.page.get_by_text(expected)).to_be_visible()

    def assert_sent(self):
        status = self.page.get_by_role("status")
        expect(status).to_contain_text(gettext("Your message has been sent"))
        expect(status).to_be_in_viewport()
        expect(self.page.get_by_role("alert")).to_have_count(0)
        self.assert_fits()

    def assert_fits(self):
        """Check that nothing makes the page scroll sideways."""
        assert self.page.evaluate("document.documentElement.scrollWidth") <= self.width


@pytest.mark.parametrize("javascript", [False, True], ids=["no-js", "js"], indirect=True)
def test_message_is_sent_once(watched_page, form, language, javascript, mailoutbox):
    page = watched_page
    scripts = []
    page.on("request", lambda sent: sent.resource_type == "script" and scripts.append(sent.url))
    page.reload(wait_until="networkidle")
    # The browser really runs without JavaScript, or with it.
    assert bool(scripts) == javascript

    form.assert_fits()
    form.fill()
    form.send()
    form.assert_sent()
    message = ContactMessage.objects.get()
    assert [message.name, message.email, message.phone, message.body] == list(VALUES.values())
    assert (message.service, message.language) == (Service.objects.first(), language)
    assert [email.to for email in mailoutbox] == [["messages@example.com"]]

    page.reload(wait_until="networkidle")
    form.assert_sent()
    assert ContactMessage.objects.count() == len(mailoutbox) == 1

    page.get_by_role("link", name=gettext("Send another message")).click()
    expect(page.get_by_role("status")).to_have_count(0)
    for label in VALUES:
        expect(form.text_field(label)).to_have_value("")
    form.fill()
    form.send()
    form.assert_sent()
    assert ContactMessage.objects.count() == len(mailoutbox) == 2


def test_errors_are_shown_and_can_be_corrected(watched_page, form, mailoutbox):
    alert = watched_page.get_by_role("alert")
    form.send()
    expect(alert).to_have_text(
        gettext("Your message was not sent. Please correct the marked fields.")
    )
    form.assert_errors(
        {
            "Full name": "Please enter your name.",
            "Email address": "Please enter your email address.",
            "Subject": "Please select a subject.",
            "Message": "Please write your message.",
        }
    )
    expect(form.text_field("Full name")).to_be_focused()
    expect(form.text_field("Full name")).to_be_in_viewport()
    form.assert_fits()

    wrong = {"Email address": "visitor@"}
    form.fill(**wrong)
    form.send()
    expect(alert).to_be_visible()
    form.assert_errors(
        {"Email address": "This email address is not valid. Please check it."},
    )
    form.assert_keeps(**wrong)
    expect(form.text_field("Email address")).to_be_focused()
    expect(form.text_field("Email address")).to_be_in_viewport()
    form.assert_fits()
    assert not ContactMessage.objects.exists()
    assert mailoutbox == []

    # Only the wrong field has to be written again.
    form.text_field("Email address").fill(VALUES["Email address"])
    form.send()
    form.assert_sent()
    assert ContactMessage.objects.count() == len(mailoutbox) == 1


def test_sixth_message_is_refused_and_the_text_is_kept(form, mailoutbox):
    page = form.page
    for _number in range(5):
        form.fill()
        form.send()
        form.assert_sent()
        page.get_by_role("link", name=gettext("Send another message")).click()
    form.fill()
    assert form.send().status == 429
    alert = page.get_by_role("alert")
    expect(alert).to_have_text(gettext("Too many messages. Please try again in an hour."))
    expect(alert).to_be_focused()
    expect(alert).to_be_in_viewport()
    form.assert_keeps()
    form.assert_errors({})
    form.assert_fits()
    assert ContactMessage.objects.count() == len(mailoutbox) == 5
