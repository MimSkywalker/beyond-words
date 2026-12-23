import re

import pytest
from django.template.loader import get_template
from django.utils.translation import override
from playwright.sync_api import expect

from core.models import SiteSettings
from tests.utils import fa

pytestmark = pytest.mark.e2e

OUTLINE = "2px solid rgb(68, 68, 65)"


def open_menu(page, width):
    """On small screens the menu and the language switch are behind a button."""
    if width < 1024:
        page.locator("[data-menu-button]").click()


def test_home_page_and_language_switch(watched_page, live_server, width):
    page = watched_page
    SiteSettings(show_resume=True).save()
    page.goto(live_server.url, wait_until="networkidle")

    expect(page).to_have_url(f"{live_server.url}/fa/")
    expect(page.locator("html")).to_have_attribute("lang", "fa")
    expect(page.locator("html")).to_have_attribute("dir", "rtl")
    expect(page.get_by_role("heading", level=1)).to_have_text(fa("Fateme Ebrahimipur"))

    # The stylesheet is applied: palette background (#f8f7f4) and text (#444441).
    expect(page.locator("body")).to_have_css("background-color", "rgb(248, 247, 244)")
    expect(page.locator("body")).to_have_css("color", "rgb(68, 68, 65)")

    # The browser really downloaded and used the Persian font.
    loaded_fonts = page.evaluate(
        """async () => {
            await document.fonts.ready;
            return [...document.fonts].filter(f => f.status === "loaded").map(f => f.family);
        }"""
    )
    assert "Shabnam" in {family.strip('"') for family in loaded_fonts}
    # The page fits the screen without sideways scrolling.
    assert page.evaluate("document.documentElement.scrollWidth") <= width

    open_menu(page, width)
    page.locator("[data-language-switch]").click()
    expect(page).to_have_url(f"{live_server.url}/en/")
    expect(page.locator("html")).to_have_attribute("lang", "en")
    expect(page.locator("html")).to_have_attribute("dir", "ltr")
    expect(page.get_by_role("heading", level=1)).to_have_text("Fateme Ebrahimipur")

    open_menu(page, width)
    page.get_by_role("navigation", name="Main menu").get_by_role("link", name="Résumé").click()
    expect(page).to_have_url(f"{live_server.url}/en/resume/")
    open_menu(page, width)
    page.locator("[data-language-switch]").click()
    expect(page).to_have_url(f"{live_server.url}/fa/resume/")
    page.wait_for_load_state("networkidle")


@pytest.mark.parametrize("language", ["fa", "en"])
def test_not_found_page(page, live_server, width, language, assert_no_green):
    SiteSettings(show_school=True).save()
    response = page.goto(f"{live_server.url}/{language}/unknown/", wait_until="networkidle")
    assert response.status == 404
    message = "This page was <em>not found</em>."
    title = fa(message) if language == "fa" else message
    expect(page.get_by_role("heading", level=1)).to_have_text(re.sub("<.*?>", "", title))
    for size in [320, 768, 1024, 1280, 1920, width]:
        page.set_viewport_size({"width": size, "height": 900})
        assert page.evaluate("document.documentElement.scrollWidth") <= size

    # The drawing is mirrored in English, but the question mark in it is not.
    for part in ["[data-drawing]", "[data-drawing] text"]:
        expect(page.locator(part)).to_have_css("scale", "none" if language == "fa" else "-1 1")

    # The big circle never runs through the buttons, except beside them on a wide screen.
    page.set_viewport_size({"width": 390, "height": 900})
    circle = page.locator("[data-drawing] circle[r='395']").bounding_box()
    button = page.locator("main .button").last.bounding_box()
    assert circle["y"] > button["y"] + button["height"]

    # Every button can be reached with the keyboard and shows it.
    page.locator("main .button").first.focus()
    page.keyboard.press("Shift+Tab")
    page.keyboard.press("Tab")
    for button in page.locator("main .button").all():
        expect(button).to_be_focused()
        expect(button).to_have_css("outline", OUTLINE)
        page.keyboard.press("Tab")
    assert_no_green(page)

    home = "Back to the homepage"
    page.get_by_role("link", name=fa(home) if language == "fa" else home).click()
    expect(page).to_have_url(f"{live_server.url}/{language}/")
    page.wait_for_load_state("networkidle")


@pytest.mark.parametrize("language", ["fa", "en"])
def test_server_error_page(page, width, language, assert_no_green):
    requests = []
    page.on("request", lambda request: requests.append(request.url))
    with override(language):
        page.set_content(get_template("500.html").render())
    for size in [320, 768, 1024, width]:
        page.set_viewport_size({"width": size, "height": 900})
        assert page.evaluate("document.documentElement.scrollWidth") <= size
    assert_no_green(page)
    page.keyboard.press("Tab")
    link = page.get_by_role("link")
    expect(link).to_be_focused()
    expect(link).to_have_css("outline", OUTLINE)
    assert requests == []
