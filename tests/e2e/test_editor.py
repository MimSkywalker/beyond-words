import re

import pytest
from playwright.sync_api import expect

from core.models import SiteSettings
from tests.testapp.factories import ArticleFactory
from tests.utils import fa

from .helpers import settle

pytestmark = [pytest.mark.e2e, pytest.mark.urls("tests.testapp.root_urls")]

DIAGRAM = "```mermaid\nflowchart TD\n    A[جمله] --> B[گروه]\n```\n"


@pytest.fixture(autouse=True)
def journal_is_on(db):
    SiteSettings(show_journal=True).save()


def open_editor(page, live_server, article=None, language="fa"):
    """Open the form of an article, and return the editor of one language."""
    target = f"{article.pk}/change" if article else "add"
    page.goto(f"{live_server.url}/admin/testapp/article/{target}/", wait_until="networkidle")
    name = "Persian" if language == "fa" else "English"
    page.locator("nav > a", has_text=re.compile(fa(name))).click()
    editor = page.locator(f".markdown-editor:has([data-markdown-editor={language}])")
    expect(editor).to_be_visible()
    return editor


def write(page, editor, text):
    editor.locator(".CodeMirror-lines").click()
    page.keyboard.press("Control+End")
    page.keyboard.insert_text(text)


def preview(editor):
    return editor.locator("iframe:not(.markdown-editor-loading)").content_frame


def button(editor, label):
    return editor.locator(f'.editor-toolbar button[title^="{fa(label)}"]').first


def test_writing_with_a_live_preview_and_saving(admin_page, live_server, width, assert_no_green):
    page = admin_page
    article = ArticleFactory(body_md_fa="", show_in_english=True, body_md_en="text")
    editor = open_editor(page, live_server, article)
    expect(editor.locator(".CodeMirror-rtl")).to_have_count(1)

    editor.locator(".CodeMirror-lines").click()
    # Key by key, with a half-space in the word.
    page.keyboard.type("واج‌شناسی ==مهم==")
    expect(preview(editor).locator("p")).to_have_text("واج‌شناسی مهم")
    expect(preview(editor).locator("mark")).to_have_text("مهم")
    expect(preview(editor).locator("html")).to_have_attribute("dir", "rtl")
    # The half-space is drawn as nothing, and not as a special character.
    expect(editor.locator(".cm-invalidchar")).to_have_count(0)

    # A formula and a diagram appear while typing.
    write(page, editor, f"\n\n$x^2$\n\n{DIAGRAM}")
    expect(preview(editor).locator(".katex").first).to_be_visible()
    expect(preview(editor).locator(".mermaid-diagram svg .node").first).to_be_visible()
    expect(editor.locator("iframe")).to_have_count(1)
    assert_no_green(page)
    assert_no_green(page.frames[-1])
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")

    page.locator("[name=_save]").click()
    expect(page).to_have_url(f"{live_server.url}/admin/testapp/article/")
    page.wait_for_load_state("networkidle")
    article.refresh_from_db()
    text = article.body_md_fa.replace("\r\n", "\n").strip()
    assert text == f"واج‌شناسی ==مهم==\n\n$x^2$\n\n{DIAGRAM}".strip()
    assert "katex" not in article.body_html_fa
    assert article.has_math_fa
    assert article.has_mermaid_fa


def test_english_editor_goes_left_to_right(admin_page, live_server, assert_no_green):
    previews = []
    admin_page.on("request", lambda r: "markdown-preview" in r.url and previews.append(r.url))
    article = ArticleFactory(body_md_en='## Syntax\n\n`code` [a](https://example.com) "b"')
    editor = open_editor(admin_page, live_server, article, "en")
    expect(editor.locator(".CodeMirror-rtl")).to_have_count(0)
    # The editor was in a closed tab, and still shows its text.
    expect(editor.locator(".CodeMirror-line").first).to_have_text("## Syntax")
    expect(preview(editor).locator("html")).to_have_attribute("dir", "ltr")
    expect(preview(editor).get_by_role("heading")).to_have_text("Syntax")
    assert_no_green(admin_page)
    settle(admin_page)
    # Without any typing it does not ask again.
    settle(admin_page)
    assert len(previews) <= 2


def test_buttons_write_the_obsidian_signs(admin_page, live_server):
    editor = open_editor(admin_page, live_server)
    editor.locator(".CodeMirror-lines").click()
    for label, text in [
        ("Highlight", "==a=="),
        ("Link to a text of this site", "[[a]]"),
        ("Image from the image library", "![[a]]"),
        ("Formula", "$a$"),
        ("Footnote", "^[a]"),
        ("Bold", "**a**"),
    ]:
        admin_page.keyboard.press("Control+a")
        admin_page.keyboard.press("Delete")
        button(editor, label).click()
        # The cursor is between the signs.
        admin_page.keyboard.type("a")
        assert editor.locator("[data-markdown-editor]").input_value() == text
    for label, tag in [
        ("Table", "table"),
        ("Note box", ".callout"),
        ("Diagram", ".mermaid-diagram"),
    ]:
        admin_page.keyboard.press("Control+a")
        admin_page.keyboard.type("b")
        button(editor, label).click()
        expect(preview(editor).locator(tag)).to_have_count(1)
        expect(preview(editor).locator("p").first).to_have_text("b")
    settle(admin_page)


def test_warnings_appear_below_the_editor(admin_page, live_server):
    editor = open_editor(admin_page, live_server)
    write(admin_page, editor, "![[lost.png]]")
    warnings = editor.locator(".markdown-editor-warnings li")
    expect(warnings).to_have_count(1)
    expect(warnings).to_contain_text("lost.png")
    write(admin_page, editor, " text")
    admin_page.keyboard.press("Control+a")
    admin_page.keyboard.type("text")
    expect(warnings).to_have_count(0)
    settle(admin_page)


def test_links_do_not_replace_the_preview(admin_page, live_server):
    text = "[a](/fa/)\n\nb[^1]\n\n" + "text\n\n" * 60 + "[^1]: note"
    editor = open_editor(admin_page, live_server, ArticleFactory(body_md_fa=text))
    page = preview(editor)
    with admin_page.expect_popup() as popup:
        page.get_by_role("link", name="a", exact=True).click()
    popup.value.wait_for_load_state("networkidle")
    assert popup.value.url == f"{live_server.url}/fa/"
    popup.value.close()

    page.locator("sup a").click()
    expect(page.locator(".footnotes")).to_be_in_viewport()
    # The next preview stays at the same place.
    write(admin_page, editor, " new")
    expect(page.locator(".footnotes")).to_contain_text("new")
    expect(page.locator(".footnotes")).to_be_in_viewport()
    settle(admin_page)


def test_problem_with_the_preview_never_touches_the_text(page, log_in, live_server):
    log_in(page)
    editor = open_editor(page, live_server)
    write(page, editor, "first")
    expect(preview(editor).locator("p")).to_have_text("first")

    page.route("**/markdown-preview/", lambda route: route.fulfill(status=500))
    write(page, editor, " second")
    status = editor.locator(".markdown-editor-status")
    expect(status).to_have_text(fa("The preview could not be updated. Your text is not lost."))
    page.unroute("**/markdown-preview/")

    cookies = page.context.cookies()
    page.context.clear_cookies()
    write(page, editor, " third")
    expect(status).to_have_text(
        fa("You are logged out. Log in on another tab, then continue here.")
    )
    expect(preview(editor).locator("p")).to_have_text("first")
    assert editor.locator("[data-markdown-editor]").input_value() == "first second third"

    page.context.add_cookies(cookies)
    write(page, editor, " fourth")
    expect(preview(editor).locator("p")).to_have_text("first second third fourth")
    expect(status).to_be_empty()
    settle(page)
