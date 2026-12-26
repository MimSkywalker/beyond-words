"""The header, its menu on small screens, and the footer."""

import pytest
from playwright.sync_api import expect

from core.models import SiteSettings
from tests.utils import fa

pytestmark = pytest.mark.e2e

SECTIONS = ["resume", "publications", "school", "journal", "contact"]
WIDTHS = [320, 390, 768, 1023, 1024, 1280, 1440]
MOBILE = {"width": 390, "height": 844}


@pytest.fixture(autouse=True)
def full_site(db):
    flags = {f"show_{section}": True for section in SECTIONS}
    SiteSettings(
        email="fateme@example.com",
        phone="+98 000 000 0000",
        tagline_fa="زبان‌شناسی، پژوهش و آموزش",
        tagline_en="Linguistics, Research and Teaching",
        footer_text_fa="زبان · ذهن · جامعه",
        footer_text_en="Language · Mind · Society",
        **flags,
    ).save()


def text(message, language):
    return fa(message) if language == "fa" else message


# The focused element, its outline, and how far the outline comes out of every box
# that would cut it off.
FOCUS = """() => {
    const element = document.activeElement;
    const style = getComputedStyle(element);
    const room = parseFloat(style.outlineOffset) + parseFloat(style.outlineWidth);
    const box = element.getBoundingClientRect();
    let outside = Math.max(-(box.left - room), box.right + room - innerWidth, -(box.top - room));
    for (let parent = element.parentElement; parent; parent = parent.parentElement) {
        if (getComputedStyle(parent).overflow === "visible") continue;
        const frame = parent.getBoundingClientRect();
        outside = Math.max(outside, frame.left - box.left + room, box.right + room - frame.right);
    }
    return {
        name: element.getAttribute("aria-label") || element.textContent.trim(),
        outline: `${style.outlineStyle} ${style.outlineWidth} ${style.outlineColor}`,
        outside,
    };
}"""
OUTLINE = "solid 2px rgb(68, 68, 65)"


def tab_through(page, count):
    """Press Tab and return the names of the focused elements, after checking their outline."""
    names = []
    for _ in range(count):
        page.keyboard.press("Tab")
        focus = page.evaluate(FOCUS)
        assert focus["outline"] == OUTLINE, focus
        assert focus["outside"] <= 0, focus
        names.append(focus["name"])
    return names


@pytest.mark.parametrize("language", ["fa", "en"])
def test_no_page_scrolls_sideways(watched_page, live_server, language):
    page = watched_page
    for path in ["", "school/"]:
        page.goto(f"{live_server.url}/{language}/{path}", wait_until="networkidle")
        for width in WIDTHS:
            page.set_viewport_size({"width": width, "height": 800})
            assert page.evaluate("document.documentElement.scrollWidth") <= width, (path, width)
            # The menu of the header stays on one line.
            assert page.locator("header").bounding_box()["height"] <= 106, width


@pytest.mark.parametrize("language", ["fa", "en"])
def test_keyboard_in_the_desktop_header(watched_page, live_server, language):
    page = watched_page
    page.set_viewport_size({"width": 1440, "height": 900})
    page.goto(f"{live_server.url}/{language}/school/", wait_until="networkidle")
    expect(page.locator("[data-menu-button]")).to_be_hidden()

    names = tab_through(page, 8)
    labels = ["Home", "Résumé", "Publications", "Linguistics School", "Journal", "Contact"]
    other = "English" if language == "fa" else fa("Persian")
    name = text("Fateme Ebrahimipur", language)
    assert names == [name, *[text(label, language) for label in labels], other]
    # The rest of the page follows: the footer has the name, six links and two icons.
    tab_through(page, 9)


def test_current_section_has_an_orange_line(watched_page, live_server, width):
    page = watched_page
    page.goto(f"{live_server.url}/fa/school/", wait_until="networkidle")
    if width < 1024:
        page.locator("[data-menu-button]").click()
    current = page.locator("header nav a[aria-current=page]")
    expect(current).to_have_text(fa("Linguistics School"))
    expect(current).to_have_css("font-weight", "700")
    line = "link => getComputedStyle(link, '::after').backgroundColor"
    assert current.evaluate(line) == "rgb(240, 128, 60)"
    assert page.locator("header nav a:not([aria-current])").first.evaluate(line) != (
        "rgb(240, 128, 60)"
    )


@pytest.mark.parametrize("language", ["fa", "en"])
def test_mobile_menu_with_the_keyboard(watched_page, live_server, language):
    page = watched_page
    page.set_viewport_size(MOBILE)
    page.goto(f"{live_server.url}/{language}/school/", wait_until="networkidle")
    button = page.locator("[data-menu-button]")
    links = page.locator("#site-menu a")
    expect(button).to_have_attribute("aria-expanded", "false")
    expect(button).to_have_accessible_name(text("Open the menu", language))
    expect(links.first).to_be_hidden()

    assert tab_through(page, 2)[1] == text("Open the menu", language)
    page.keyboard.press("Enter")
    expect(button).to_have_attribute("aria-expanded", "true")
    expect(button).to_have_accessible_name(text("Close the menu", language))
    expect(links.first).to_be_visible()

    # Six sections, the other language, email and phone: all with a visible outline.
    names = tab_through(page, 9)
    assert names[0] == text("Home", language)
    assert names[3] == text("Linguistics School", language)
    assert names[6] == ("English" if language == "fa" else fa("Persian"))
    assert names[7].endswith("fateme@example.com")
    assert names[8].endswith("+98 000 000 0000")
    # The page behind the menu cannot be reached.
    page.keyboard.press("Tab")
    assert page.evaluate("!document.activeElement.closest('main, footer')")
    assert page.evaluate("getComputedStyle(document.documentElement).overflowY") == "hidden"

    page.keyboard.press("Escape")
    expect(button).to_have_attribute("aria-expanded", "false")
    expect(button).to_be_focused()
    expect(links.first).to_be_hidden()
    assert page.evaluate("document.querySelectorAll('[inert]').length") == 0


@pytest.mark.parametrize("language", ["fa", "en"])
def test_mobile_menu_with_the_mouse(watched_page, live_server, language):
    page = watched_page
    page.set_viewport_size(MOBILE)
    page.goto(f"{live_server.url}/{language}/", wait_until="networkidle")
    button = page.locator("[data-menu-button]")
    button.click()
    # It covers the whole screen.
    page.wait_for_function("document.getAnimations().length === 0")
    box = page.locator("#site-menu").bounding_box()
    assert (box["x"], box["width"], box["y"] + box["height"]) == (0, 390, 844)
    button.click()
    expect(page.locator("#site-menu")).to_be_hidden()

    button.click()
    page.locator("#site-menu").get_by_role("link", name=text("Journal", language)).click()
    expect(page).to_have_url(f"{live_server.url}/{language}/journal/")
    expect(page.locator("#site-menu")).to_be_hidden()
    page.wait_for_load_state("networkidle")

    # A page that comes back with the "back" button does not come back with an open menu.
    page.go_back(wait_until="networkidle")
    expect(page.locator("#site-menu")).to_be_hidden()
    # The Esc key does nothing while the menu is closed.
    page.keyboard.press("Escape")
    expect(button).not_to_be_focused()


def test_menu_closes_when_the_window_becomes_wide(watched_page, live_server):
    page = watched_page
    page.set_viewport_size(MOBILE)
    page.goto(f"{live_server.url}/fa/", wait_until="networkidle")
    page.locator("[data-menu-button]").click()
    page.set_viewport_size({"width": 1200, "height": 800})
    expect(page.locator("[data-menu-button]")).to_have_attribute("aria-expanded", "false")
    assert page.evaluate("document.querySelectorAll('[inert]').length") == 0
    expect(page.locator("header nav a").first).to_be_visible()


def test_every_part_of_the_menu_can_be_reached_on_a_short_screen(watched_page, live_server):
    page = watched_page
    page.set_viewport_size({"width": 568, "height": 320})
    page.goto(f"{live_server.url}/fa/", wait_until="networkidle")
    page.locator("[data-menu-button]").click()
    phone = page.locator("#site-menu a[href^='tel:']")
    phone.scroll_into_view_if_needed()
    expect(phone).to_be_in_viewport()


@pytest.mark.parametrize(("setting", "count"), [("reduce", 0), ("no-preference", 1)])
def test_menu_moves_only_if_the_visitor_allows_it(watched_page, live_server, setting, count):
    page = watched_page
    page.emulate_media(reduced_motion=setting)
    page.set_viewport_size(MOBILE)
    page.goto(f"{live_server.url}/fa/", wait_until="networkidle")
    animations = page.evaluate(
        """() => {
            document.querySelector("[data-menu-button]").click();
            return document.getAnimations().length;
        }"""
    )
    assert animations == count


def test_without_scripts_the_footer_is_the_menu(browser, live_server):
    context = browser.new_context(java_script_enabled=False, viewport=MOBILE)
    page = context.new_page()
    page.goto(f"{live_server.url}/fa/")
    expect(page.locator("[data-menu-button]")).to_be_hidden()
    expect(page.locator("footer nav a")).to_have_count(6)
    page.locator("footer nav a").last.click()
    expect(page).to_have_url(f"{live_server.url}/fa/contact/")
    context.close()


@pytest.mark.parametrize("language", ["fa", "en"])
def test_link_in_the_credit_looks_like_plain_text(page, live_server, width, language):
    page.route("http://momone.ir/", lambda route: route.fulfill(body="The site of the builder"))
    url = f"{live_server.url}/{language}/school/"
    footer = page.locator("body > footer")
    link = footer.locator('a[href="http://momone.ir/"]')

    page.goto(url, wait_until="networkidle")
    first = footer.screenshot()
    link.hover()
    assert footer.screenshot() == first
    expect(link).to_have_css("text-decoration-line", "none")

    # The same text without a link has exactly the same look.
    page.mouse.move(0, 0)
    link.evaluate("link => link.replaceWith(...link.childNodes)")
    assert footer.screenshot() == first

    page.reload(wait_until="networkidle")
    link.click()
    expect(page).to_have_url("http://momone.ir/")
    page.goto(url, wait_until="networkidle")
    page.mouse.move(0, 0)
    assert footer.screenshot() == first

    footer.locator("nav a").last.focus()
    # The email, the phone, and then the name.
    assert tab_through(page, 3)[-1] == link.inner_text()
    assert footer.screenshot() != first
