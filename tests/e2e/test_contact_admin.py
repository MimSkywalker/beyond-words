import pytest
from playwright.sync_api import expect

from contact.tests.factories import ContactMessageFactory
from contact.tests.utils import restore_default_services

from .helpers import get_side

pytestmark = pytest.mark.e2e


def test_contact_pages_use_no_green_and_no_other_site(admin_page, live_server, assert_no_green):
    page = admin_page
    restore_default_services()
    read, unread = ContactMessageFactory(is_read=True), ContactMessageFactory()
    paths = ["service/", "service/add/", "contactmessage/", f"contactmessage/{read.pk}/change/"]
    for path in paths:
        page.goto(f"{live_server.url}/admin/contact/{path}", wait_until="networkidle")
        expect(page.locator(".sidebar-badge")).to_have_text("۱")
        assert_no_green(page)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.goto(f"{live_server.url}/admin/contact/contactmessage/{unread.pk}/change/")
    expect(page.locator(".sidebar-badge")).to_have_count(0)


def test_icon_is_chosen_by_its_picture(admin_page, live_server):
    page = admin_page
    page.goto(f"{live_server.url}/admin/contact/service/add/", wait_until="networkidle")
    icons = page.locator("#id_icon svg")
    expect(icons).to_have_count(14)
    assert icons.first.bounding_box()["width"] == 24
    icons.nth(3).click()
    expect(page.locator("[name=icon]:checked")).to_have_value("file-search")


def test_action_bar_counts_with_persian_digits(admin_page, live_server):
    page = admin_page
    ContactMessageFactory.create_batch(4)
    page.goto(f"{live_server.url}/admin/contact/contactmessage/", wait_until="networkidle")
    boxes, counter = page.locator("input.action-select"), page.locator(".action-counter")
    boxes.nth(0).check()
    expect(counter).to_have_text("۱ از ۴ انتخاب شده")
    boxes.nth(1).check()
    expect(counter).to_have_text("۲ از ۴ انتخاب شده")
    page.locator("#action-toggle").check()
    expect(counter).to_have_text("۴ از ۴ انتخاب شده")
    page.locator("#action-toggle").uncheck()
    expect(counter).to_have_text("۰ از ۴ انتخاب شده")


@pytest.mark.parametrize(
    ("body", "side"),
    [
        ("سلام،\nیک پرسش دارم.", "right"),
        ("IPA چیست؟\nممنونم.", "right"),
        ("Hello,\nI have a question.", "left"),
    ],
)
def test_message_starts_on_the_side_of_its_language(admin_page, live_server, body, side):
    page = admin_page
    message = ContactMessageFactory(body=body)
    url = f"{live_server.url}/admin/contact/contactmessage/{message.pk}/change/"
    page.goto(url, wait_until="networkidle")
    text = page.locator(".visitor-text")
    assert get_side(text) == side
    assert text.inner_text() == body
