from urllib.parse import urlsplit

import pytest
from playwright.sync_api import expect

from tests.utils import fa

pytestmark = pytest.mark.e2e


@pytest.mark.parametrize("width", [1440, 390], ids=["desktop", "mobile"])
def test_hello_page_in_a_real_browser(page, live_server, width):
    responses, failed, script_errors = [], [], []
    page.on("response", lambda response: responses.append(response))
    page.on("requestfailed", lambda request: failed.append(request.url))
    page.on("pageerror", lambda error: script_errors.append(str(error)))

    page.set_viewport_size({"width": width, "height": 900})
    page.goto(live_server.url, wait_until="networkidle")

    expect(page.get_by_role("heading", level=1)).to_have_text(fa("Hello"))
    expect(page.get_by_text(fa("The database is connected."))).to_be_visible()
    expect(page.locator("html")).to_have_attribute("lang", "fa")
    expect(page.locator("html")).to_have_attribute("dir", "rtl")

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

    # Nothing may come from another site, and every file must exist.
    site = urlsplit(live_server.url).netloc
    assert {urlsplit(response.url).netloc for response in responses} == {site}
    assert [response.url for response in responses if response.status >= 400] == []
    assert failed == []
    assert script_errors == []

    # The page fits the screen without sideways scrolling.
    assert page.evaluate("document.documentElement.scrollWidth") <= width
