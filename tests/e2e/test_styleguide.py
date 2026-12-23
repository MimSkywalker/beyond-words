import pytest
from django.core.management import call_command
from playwright.sync_api import expect

from .helpers import settle

pytestmark = [pytest.mark.e2e, pytest.mark.usefixtures("uploaded_files")]


@pytest.fixture(autouse=True)
def demo_images(db, settings):
    settings.DEBUG = True
    call_command("seed_demo", "--only=core", verbosity=0)
    # The server of the tests shows the pages of the live site.
    settings.DEBUG = False


@pytest.mark.parametrize("language", ["fa", "en"])
def test_sample_page(watched_page, live_server, width, language, assert_no_green):
    page = watched_page
    page.goto(f"{live_server.url}/{language}/dev/styleguide/", wait_until="networkidle")
    article = page.locator("main > article")
    expect(article.locator(".mermaid-diagram svg .node")).to_have_count(5)
    expect(article.locator(".math-block .katex")).to_have_count(1)
    images = article.locator("figure img")
    expect(images).to_have_count(3)
    column = article.locator("figure").first.bounding_box()["width"]
    # Two images have a width in the text, such as ![[name|420]]. The last one has its own width.
    for image, wanted in zip(images.all(), [420, 360, 800], strict=True):
        image.scroll_into_view_if_needed()
        expect(image).to_have_js_property("complete", True)
        assert image.evaluate("image => image.naturalWidth") == 800
        assert image.bounding_box()["width"] == min(wanted, column)
    assert_no_green(page)
    # The components: every color of the palette is really there.
    swatches = page.locator("[data-components] li > span")
    colors = swatches.evaluate_all("all => all.map(e => getComputedStyle(e).backgroundColor)")
    assert len(set(colors)) == 7
    # Nothing on the page is wider than the screen, and the wide table moves in its own box.
    for size in [320, 768, 1024, width]:
        page.set_viewport_size({"width": size, "height": 900})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        if size == 320:
            assert article.locator(".table-box").last.evaluate("e => e.scrollWidth > e.clientWidth")


def test_editors_with_live_preview(admin_page, live_server, width, assert_no_green):
    page = admin_page
    page.goto(f"{live_server.url}/fa/dev/styleguide/")
    for language, text in [("fa", "==تازه=="), ("en", "==new==")]:
        editor = page.locator(f".markdown-editor:has([data-markdown-editor={language}])")
        content = editor.locator("iframe:not(.markdown-editor-loading)").content_frame
        # The sample text, with its formula and its diagram.
        expect(content.locator(".mermaid-diagram svg .node").first).to_be_visible()
        expect(content.locator(".katex-display")).to_have_count(1)

        editor.locator(".CodeMirror-lines").click()
        page.keyboard.press("Control+a")
        page.keyboard.insert_text(f"{text} $z$\n\n```mermaid\nflowchart TD\n    Z\n```")
        expect(content.locator("mark")).to_have_text(text.strip("="))
        expect(content.locator(".katex")).to_have_count(1)
        expect(content.locator(".mermaid-diagram .node")).to_have_count(1)
    settle(page)
    assert_no_green(page)
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
