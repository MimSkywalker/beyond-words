"""The email about a new message, as a browser shows it."""

import pytest
from playwright.sync_api import expect

from contact.notification import build_email
from contact.tests.factories import ContactMessageFactory

from .helpers import get_side

pytestmark = [pytest.mark.e2e, pytest.mark.django_db]

LONG_WORD = "word" * 100


@pytest.fixture
def show_email(page):
    def run(width, **values):
        message = ContactMessageFactory(**values)
        url = f"https://example.com/admin/contact/contactmessage/{message.pk}/change/"
        email = build_email(message, "messages@example.com", url)
        page.set_viewport_size({"width": width, "height": 900})
        page.set_content(email.alternatives[0][0])
        return page

    return run


@pytest.mark.parametrize("width", [320, 390, 600, 1024])
def test_email_fits_its_window(show_email, width):
    page = show_email(
        width,
        name="n" * 100,
        email=f"{'a' * 60}@{'b' * 60}.example.com",
        subject=LONG_WORD[:200],
        body=f"First line\n{LONG_WORD}\n" + "text " * 900,
    )
    assert page.evaluate("document.documentElement.scrollWidth") <= width
    # No text comes out of the white card.
    card = page.locator("table table").first.bounding_box()
    assert card["width"] <= 600
    for part in page.locator("td, th, h1, h2, p, a").all():
        if part.locator("table").count() == 0:
            box = part.bounding_box()
            assert box["x"] >= card["x"] - 12
            assert box["x"] + box["width"] <= card["x"] + card["width"] + 12


@pytest.mark.parametrize(
    ("body", "side"),
    [
        ("سلام،\nیک پرسش دارم.", "right"),
        ("IPA چیست؟\nممنونم.", "right"),
        ("Hello,\nI have a question.", "left"),
    ],
)
def test_message_starts_on_the_side_of_its_language(show_email, body, side):
    page = show_email(390, body=body)
    cell = page.locator("[data-body]")
    assert get_side(cell) == side
    # Both lines are there.
    assert cell.inner_text() == body


def test_button_has_dark_text_on_orange(show_email):
    page = show_email(390)
    expect(page.locator("[data-button] span")).to_have_css("color", "rgb(68, 68, 65)")
    expect(page.locator("[data-button]").locator("..")).to_have_css(
        "background-color", "rgb(240, 128, 60)"
    )


def test_email_without_its_styles_is_still_in_order(show_email):
    page = show_email(390, name="Sample Visitor", body="First line\nSecond line")
    page.evaluate(
        """() => document.querySelectorAll("*").forEach((element) => {
            ["style", "bgcolor", "width", "align"].forEach((name) => element.removeAttribute(name));
        })"""
    )
    text = page.locator("body").inner_text()
    parts = ["نام فرستنده", "Sample Visitor", "sender@example.com", "+98 000 000 0000"]
    parts += ["متن پیام", "First line\nSecond line", "https://example.com/admin/", "زبان صفحه"]
    places = [text.index(part) for part in parts]
    assert places == sorted(places)
    # Labels and values are still next to each other, and the email is still Persian.
    label = page.locator("th").first.bounding_box()
    value = page.locator("td strong").bounding_box()
    assert label["x"] > value["x"]
    assert label["y"] == pytest.approx(value["y"], abs=4)
