from urllib.parse import urlsplit

import pytest
from playwright.sync_api import expect

from core.models import SiteSettings
from tests.utils import fa

pytestmark = pytest.mark.e2e


@pytest.fixture
def watched_page(page, live_server):
    """A page that fails the test on a missing file, script error or outside request."""
    responses, failed, script_errors = [], [], []
    page.on("response", lambda response: responses.append(response))
    page.on("requestfailed", lambda request: failed.append(request.url))
    page.on("pageerror", lambda error: script_errors.append(str(error)))
    yield page
    site = urlsplit(live_server.url).netloc
    assert {urlsplit(response.url).netloc for response in responses} == {site}
    assert [response.url for response in responses if response.status >= 400] == []
    assert failed == []
    assert script_errors == []


@pytest.fixture(params=[1440, 390], ids=["desktop", "mobile"])
def width(request, page):
    page.set_viewport_size({"width": request.param, "height": 900})
    return request.param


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

    page.locator("[data-language-switch]").click()
    expect(page).to_have_url(f"{live_server.url}/en/")
    expect(page.locator("html")).to_have_attribute("lang", "en")
    expect(page.locator("html")).to_have_attribute("dir", "ltr")
    expect(page.get_by_role("heading", level=1)).to_have_text("Fateme Ebrahimipur")

    page.get_by_role("navigation", name="Main menu").get_by_role("link", name="Résumé").click()
    expect(page).to_have_url(f"{live_server.url}/en/resume/")
    page.locator("[data-language-switch]").click()
    expect(page).to_have_url(f"{live_server.url}/fa/resume/")
    page.wait_for_load_state("networkidle")


@pytest.mark.parametrize("language", ["fa", "en"])
def test_not_found_page(page, live_server, width, language):
    response = page.goto(f"{live_server.url}/{language}/unknown/", wait_until="networkidle")
    assert response.status == 404
    message = "This page was not found."
    expect(page.get_by_role("heading", level=1)).to_have_text(
        fa(message) if language == "fa" else message
    )
    assert page.evaluate("document.documentElement.scrollWidth") <= width

    home = "Back to the homepage"
    page.get_by_role("link", name=fa(home) if language == "fa" else home).click()
    expect(page).to_have_url(f"{live_server.url}/{language}/")
    page.wait_for_load_state("networkidle")
