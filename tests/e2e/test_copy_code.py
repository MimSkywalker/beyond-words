"""The copy buttons of the image library, and pasting the code in an editor."""

import pytest
from playwright.sync_api import expect

from core.models import MediaImage
from tests.utils import fa

from .test_styleguide import demo_images  # noqa: F401

pytestmark = [pytest.mark.e2e, pytest.mark.usefixtures("demo_images", "uploaded_files")]

NAME = "demo-vowels.png"
CODE = f"![[{NAME}]]"


def read_clipboard(page):
    return page.evaluate("navigator.clipboard.readText()")


@pytest.fixture
def library(admin_page):
    admin_page.context.grant_permissions(["clipboard-read", "clipboard-write"])
    return admin_page


@pytest.mark.parametrize("place", ["list", "form"])
@pytest.mark.parametrize("has_clipboard", [True, False])
def test_copy_button(library, live_server, assert_no_green, place, has_clipboard):
    page = library
    if not has_clipboard:
        # What a page without HTTPS sees when its address is not localhost.
        page.add_init_script(
            "window.realClipboard = navigator.clipboard;"
            "Object.defineProperty(navigator, 'clipboard', { value: undefined });"
        )
    image = MediaImage.objects.get(name=NAME)
    path = f"{image.pk}/change/" if place == "form" else ""
    page.goto(f"{live_server.url}/admin/core/mediaimage/{path}", wait_until="networkidle")

    button = page.locator(f'button[data-copy="{CODE}"]')
    expect(button).to_have_text(fa("Copy"))
    button.click()
    expect(button).to_have_text(fa("Copied"))
    assert_no_green(page)
    clipboard = "navigator.clipboard" if has_clipboard else "window.realClipboard"
    assert page.evaluate(f"{clipboard}.readText()") == CODE
    # The confirmation goes away, and the button did not send the form.
    expect(button).to_have_text(fa("Copy"))
    assert page.url.endswith(f"/mediaimage/{path}")


def test_code_selected_with_the_mouse_still_shows_the_image(library, live_server):
    page = library
    page.goto(f"{live_server.url}/admin/core/mediaimage/", wait_until="networkidle")
    box = page.locator("code", has_text=NAME).bounding_box()
    middle = box["y"] + box["height"] / 2
    page.mouse.move(box["x"] + box["width"] + 25, middle)
    page.mouse.down()
    page.mouse.move(box["x"] - 100, middle, steps=12)
    page.mouse.up()
    page.keyboard.press("Control+c")
    copied = read_clipboard(page)
    assert CODE in copied
    assert copied.startswith("\t"), "the browser did not add the tab this test is about"

    page.goto(f"{live_server.url}/fa/dev/styleguide/")
    editor = page.locator(".markdown-editor").first
    editor.locator(".CodeMirror-lines").click()
    page.keyboard.press("Control+a")
    page.keyboard.press("Control+v")
    preview = editor.locator("iframe:not(.markdown-editor-loading)").content_frame
    # The sample text also has this image, so wait until it is the only one.
    expect(preview.locator("img")).to_have_count(1)
    expect(preview.locator("figure img")).to_have_attribute("src", f"/media/library/{NAME}")
    expect(preview.locator("pre")).to_have_count(0)
