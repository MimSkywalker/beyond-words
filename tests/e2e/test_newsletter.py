"""The pages and the emails of the newsletter in a browser."""

import re

import pytest
from playwright.sync_api import expect

from core.models import SiteSettings, Subscriber
from core.newsletter.emails import (
    build_already_subscribed,
    build_confirmation,
    build_newsletter,
)
from core.tests.factories import NewsletterFactory, SubscriberFactory
from school.tests.factories import EpisodeFactory, LessonFactory, default_author, image_file

from .helpers import get_side

pytestmark = [pytest.mark.e2e, pytest.mark.django_db]

LONG_WORD = "word" * 45
TOKEN = "t" * 43


@pytest.fixture(autouse=True)
def site(settings, live_server):
    settings.SITE_URL = live_server.url
    default_author()
    SiteSettings(show_school=True, tagline_fa="زبان‌شناسی", tagline_en="Linguistics").save()


# The pages


def check_card(page, icon):
    """One card in the middle of the page, with its icon, one title and nothing outside it."""
    width = page.viewport_size["width"]
    assert page.evaluate("document.documentElement.scrollWidth") == width
    box = page.locator("[data-newsletter-card]").bounding_box()
    assert box["width"] == min(width - 40, 720)
    assert box["x"] == pytest.approx((width - box["width"]) / 2, abs=1)
    expect(page.locator("main h1")).to_have_count(1)
    expect(page.locator(f"[data-newsletter-card] .icon >> nth={icon}")).to_be_visible()


@pytest.mark.parametrize("size", [320, 390, 1440])
@pytest.mark.parametrize("language", ["fa", "en"])
def test_whole_way_from_the_homepage_to_leaving(
    watched_page, live_server, mailoutbox, assert_no_green, size, language
):
    page = watched_page
    page.set_viewport_size({"width": size, "height": 900})
    page.goto(f"{live_server.url}/{language}/")
    box = page.locator("[data-newsletter]")
    box.locator("input[type=email]").fill("reader@example.com")
    box.locator("button").click()
    page.wait_for_url("**/newsletter/check-email/")
    check_card(page, 0)
    expect(page.locator("main bdi")).to_have_text("reader@example.com")

    def open_link(email):
        found = re.search(r"http://\S+/newsletter/(?:confirm|unsubscribe)/\S+/", email.body)
        page.goto(found[0])
        check_card(page, 0)
        button = page.locator("[data-newsletter-card] button")
        expect(button).to_have_css("color", "rgb(68, 68, 65)")
        assert_no_green(page)
        button.click()
        page.wait_for_load_state()
        check_card(page, 0)

    open_link(mailoutbox[0])
    reader = Subscriber.objects.get()
    assert reader.status == Subscriber.Status.CONFIRMED
    open_link(build_newsletter(NewsletterFactory(language=language), reader))
    reader.refresh_from_db()
    assert reader.status == Subscriber.Status.UNSUBSCRIBED


@pytest.mark.parametrize("size", [320, 390, 1440])
def test_form_and_invalid_link_have_the_same_card(page, live_server, size):
    page.set_viewport_size({"width": size, "height": 900})
    page.goto(f"{live_server.url}/fa/newsletter/")
    check_card(page, 0)
    field = page.locator("[data-newsletter-card] input[type=email]")
    field.fill("name@")
    page.locator("[data-newsletter-card] button").click()
    check_card(page, 0)
    expect(field).to_be_focused()
    expect(field).to_have_accessible_description(re.compile(r"\S"))
    page.goto(f"{live_server.url}/fa/newsletter/confirm/wrong/")
    check_card(page, 0)


# The emails


@pytest.fixture
def emails():
    """Return the three emails of a language, with long texts."""

    def run(language):
        reader = SubscriberFactory(language=language, confirm_token=TOKEN)
        newsletter = NewsletterFactory(
            language=language, subject=f"Subject {LONG_WORD}", summary=LONG_WORD, body_md=LONG_WORD
        )
        long = {"title_fa": LONG_WORD, "title_en": LONG_WORD, "translated": True}
        newsletter.lessons.add(LessonFactory(cover=image_file(), **long))
        newsletter.episodes.add(EpisodeFactory(**long))
        built = [
            build_newsletter(newsletter, reader),
            build_confirmation(reader),
            build_already_subscribed(reader, language),
        ]
        return [email.alternatives[0][0] for email in built]

    return run


@pytest.mark.parametrize("language", ["fa", "en"])
def test_emails_fit_every_window(page, live_server, emails, uploaded_files, language):
    failed = []
    page.on("requestfailed", lambda request: failed.append(request.url))
    page.goto(f"{live_server.url}/fa/newsletter/")
    for html in emails(language):
        for width in [320, 390, 600, 1024]:
            page.set_viewport_size({"width": width, "height": 900})
            page.set_content(html, wait_until="load")
            assert page.evaluate("document.documentElement.scrollWidth") == width
            layout = page.locator("table table").first.bounding_box()
            assert layout["width"] == min(width, 600)
        assert get_side(page.locator("h1")) == ("right" if language == "fa" else "left")
        for button in page.locator("td[bgcolor='#F0803C'] a span").all():
            expect(button).to_have_css("color", "rgb(68, 68, 65)")
    assert failed == []


def test_banner_leaves_room_for_the_title(page, live_server):
    """The drawing is on the side where the text ends, and the text stops before it."""
    page.goto(f"{live_server.url}/fa/newsletter/")
    for language, side in [("fa", "left"), ("en", "right")]:
        reader = SubscriberFactory(language=language, confirm_token=language * 20)
        page.set_content(build_confirmation(reader).alternatives[0][0])
        banner = page.locator("td", has=page.locator("h1")).last
        image = banner.evaluate("(cell) => getComputedStyle(cell).backgroundImage")
        address = re.search(r'url\("(.+)"\)', image)[1]
        assert address.startswith(live_server.url)
        assert page.request.get(address).headers["content-type"] == "image/png"
        for width in [320, 600]:
            page.set_viewport_size({"width": width, "height": 900})
            cell, title = banner.bounding_box(), page.locator("h1").bounding_box()
            if side == "left":
                room = title["x"] - cell["x"]
            else:
                room = cell["x"] + cell["width"] - title["x"] - title["width"]
            assert room >= cell["width"] / 3


def test_emails_are_readable_without_pictures(page, live_server, emails):
    page.route(re.compile(r"\.(png|jpg)$"), lambda route: route.abort())
    page.goto(f"{live_server.url}/fa/newsletter/")
    page.set_content(emails("fa")[0])
    banner = page.locator("td", has=page.locator("h1")).last
    expect(banner).to_have_css("background-color", "rgb(222, 226, 228)")
    expect(page.locator("h1")).to_have_css("color", "rgb(68, 68, 65)")
    assert LONG_WORD in page.locator("body").inner_text()
