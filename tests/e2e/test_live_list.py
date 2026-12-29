"""The topics and the pages of the school change without a new page (static/js/live-list.js)."""

import re
from datetime import UTC, datetime, timedelta

import pytest
from playwright.sync_api import expect

from core.models import SiteSettings
from school.tests.factories import LessonFactory, TopicFactory
from tests.utils import fa

pytestmark = pytest.mark.e2e

CARDS = "[data-lessons] article"


@pytest.fixture
def school(watched_page, live_server):
    SiteSettings(show_school=True).save()
    syntax = TopicFactory(slug="syntax", name_fa="نحو", name_en="Syntax")
    sounds = TopicFactory(slug="sounds", name_fa="آواشناسی", name_en="Phonetics")
    first = datetime(2026, 1, 1, tzinfo=UTC)
    for day in range(12):
        LessonFactory(
            topic=syntax if day < 10 else sounds,
            translated=True,
            published_at=first + timedelta(days=day),
        )
    page = watched_page
    page.set_viewport_size({"width": 1440, "height": 800})
    page.goto(f"{live_server.url}/fa/school/", wait_until="networkidle")
    # It is gone after a normal page load.
    page.evaluate("window.isSamePage = true")
    return page


def is_same_page(page):
    return page.evaluate("window.isSamePage === true")


def topic(page, name):
    return page.locator("[data-topics] a", has_text=name)


def page_link(page, name):
    return page.get_by_role("link", name=name, exact=True)


def expect_topic(page, name, path, count):
    expect(page.locator("[data-topics] [aria-current]")).to_have_text(name)
    expect(page).to_have_url(re.compile(re.escape(path) + "$"))
    expect(page.locator("[data-count]")).to_have_text(f"{count} مطلب")


def test_topic_changes_everything_that_depends_on_it(school):
    page = school
    all_title = page.title()
    topic(page, "آواشناسی").click()
    expect_topic(page, "آواشناسی", "/fa/school/topic/sounds/", "۲")
    expect(page.locator(CARDS)).to_have_count(2)
    expect(page).to_have_title(f"آواشناسی | {all_title}")
    expect(page.locator("[data-language-switch]").first).to_have_attribute(
        "href", "/en/school/topic/sounds/"
    )
    expect(page.locator("[data-live-status]")).to_have_text("۲ مطلب")
    expect(topic(page, "آواشناسی")).to_be_focused()
    assert is_same_page(page)

    page.locator("[data-language-switch]").first.click()
    expect(page.locator("[data-topics] [aria-current]")).to_have_text("Phonetics")
    expect(page).to_have_url(re.compile("/en/school/topic/sounds/$"))


def test_page_number_goes_to_the_top_of_the_list(school):
    page = school
    topic(page, "نحو").click()
    expect_topic(page, "نحو", "/fa/school/topic/syntax/", "۱۰")
    page_link(page, "۲").click()
    expect_topic(page, "نحو", "/fa/school/topic/syntax/?page=2", "۱۰")
    expect(page.locator(CARDS)).to_have_count(1)
    expect(page.locator("[data-live-start]")).to_be_focused()
    expect(page.locator("[data-live-status]")).to_have_text("۱۰ مطلب، صفحهٔ ۲ از ۲")
    # The list is too short to reach the top of the window here, so it is only in view.
    expect(page.locator("[data-live-start]")).to_be_in_viewport()
    page_link(page, "۱").click()
    expect(page.locator(CARDS)).to_have_count(9)
    top = page.locator("[data-live-list]").evaluate("e => e.getBoundingClientRect().top")
    assert abs(top) < 1
    assert is_same_page(page)


def test_back_and_forward(school):
    page = school
    topic(page, "نحو").click()
    expect_topic(page, "نحو", "/fa/school/topic/syntax/", "۱۰")
    page_link(page, "۲").scroll_into_view_if_needed()
    place = page.evaluate("scrollY")
    page_link(page, "۲").click()
    expect(page.locator(CARDS)).to_have_count(1)
    page.go_back()
    expect_topic(page, "نحو", "/fa/school/topic/syntax/", "۱۰")
    expect(page.locator(CARDS)).to_have_count(9)
    page.wait_for_function("place => Math.abs(scrollY - place) < 2", arg=place)
    page.go_back()
    expect_topic(page, fa("All"), "/fa/school/", "۱۲")
    expect(page.locator("[data-language-switch]").first).to_have_attribute("href", "/en/school/")
    page.go_forward()
    page.go_forward()
    expect_topic(page, "نحو", "/fa/school/topic/syntax/?page=2", "۱۰")
    expect(page.locator(CARDS)).to_have_count(1)
    assert is_same_page(page)
    # A lesson and back: the whole page, and not only the part for the script.
    page.locator(f"{CARDS} a").click()
    expect(page.locator("article.prose")).to_be_visible()
    page.go_back()
    expect_topic(page, "نحو", "/fa/school/topic/syntax/?page=2", "۱۰")
    expect(page.locator("header[data-site-header]")).to_be_visible()


def hold_answers(page, part):
    """Keep the answers for one address back, until the returned list is emptied."""
    held = []
    page.route(
        lambda url: part in url,
        lambda route: (
            held.append(route) if "x-partial" in route.request.headers else route.continue_()
        ),
    )
    return held


def test_quick_second_click_wins(school):
    page = school
    held = hold_answers(page, "/topic/syntax/")
    topic(page, "نحو").click()
    expect(page.locator("[data-live-list]")).to_have_attribute("aria-busy", "true")
    topic(page, "آواشناسی").click()
    expect_topic(page, "آواشناسی", "/fa/school/topic/sounds/", "۲")
    assert len(held) == 1
    page.wait_for_timeout(300)
    expect_topic(page, "آواشناسی", "/fa/school/topic/sounds/", "۲")
    assert is_same_page(page)
    page.go_back()
    expect_topic(page, fa("All"), "/fa/school/", "۱۲")


def test_lesson_opens_while_a_topic_is_loading(school):
    page = school
    hold_answers(page, "/topic/syntax/")
    topic(page, "نحو").click()
    page.locator(f"{CARDS} a").first.click()
    expect(page.locator("article.prose")).to_be_visible()
    page.wait_for_timeout(300)
    assert "/school/lessons/" in page.url


@pytest.mark.parametrize("problem", ["network", "server"])
def test_problem_opens_the_link_normally(page, live_server, school, problem):
    def break_answer(route):
        if "x-partial" not in route.request.headers:
            route.continue_()
        elif problem == "network":
            route.abort("aborted")
        else:
            # The answer has no list in it.
            route.fulfill(status=200, content_type="text/html", body="<p>Other</p>")

    page.route("**/topic/**", break_answer)
    topic(page, "نحو").click()
    expect_topic(page, "نحو", "/fa/school/topic/syntax/", "۱۰")
    page.wait_for_load_state("networkidle")
    assert not is_same_page(page)
    page.go_back()
    expect_topic(page, fa("All"), "/fa/school/", "۱۲")


def test_click_with_a_key_opens_a_new_tab(school):
    page = school
    with page.context.expect_page() as other:
        topic(page, "نحو").click(modifiers=["ControlOrMeta"])
    other.value.wait_for_url("**/topic/syntax/")
    assert page.url.endswith("/fa/school/")


def test_topics_and_pages_with_the_keyboard(school):
    page = school
    topic(page, "نحو").focus()
    page.keyboard.press("Enter")
    expect_topic(page, "نحو", "/fa/school/topic/syntax/", "۱۰")
    expect(topic(page, "نحو")).to_be_focused()
    page.keyboard.press("Tab")
    expect(topic(page, "آواشناسی")).to_be_focused()


def test_school_without_scripts(browser, live_server, school):
    context = browser.new_context(java_script_enabled=False)
    page = context.new_page()
    page.goto(f"{live_server.url}/fa/school/")
    topic(page, "نحو").click()
    expect_topic(page, "نحو", "/fa/school/topic/syntax/", "۱۰")
    page_link(page, "۲").click()
    expect_topic(page, "نحو", "/fa/school/topic/syntax/?page=2", "۱۰")
    context.close()
