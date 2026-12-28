"""What only a browser can show about the school page and the page of a lesson."""

import re
from datetime import UTC, datetime

import pytest
from django.core.management import call_command
from playwright.sync_api import expect

from core.models import SiteSettings
from resume.tests.factories import pdf_file
from school.models import Lesson, LessonAttachment
from school.tests.factories import FAQFactory, LessonFactory, TopicFactory, default_author
from tests.utils import fa

pytestmark = [pytest.mark.e2e, pytest.mark.usefixtures("uploaded_files")]

PARAGRAPH = "این یک جملهٔ نمونه برای پر کردن صفحه است. " * 30
BODY = "\n\n".join(f"## بخش {number}\n\n{PARAGRAPH}\n\n{PARAGRAPH}" for number in range(1, 6))


@pytest.fixture
def lesson(db):
    SiteSettings(show_school=True).save()
    lesson = LessonFactory(
        slug="sounds",
        topic=TopicFactory(name_fa="آواشناسی", name_en="Phonetics"),
        body_md_fa=BODY,
        body_md_en=BODY.replace("بخش", "Part"),
        show_in_english=True,
    )
    for number in [1, 2]:
        FAQFactory(item=lesson, question_fa=f"پرسش {number}؟", answer_fa=f"پاسخ {number}")
    LessonAttachment(lesson=lesson, title_fa="جزوه", file=pdf_file()).save()
    return lesson


def open_lesson(page, live_server, language="fa"):
    page.goto(f"{live_server.url}/{language}/school/lessons/sounds/", wait_until="networkidle")


def test_contents_with_the_keyboard(watched_page, live_server, lesson, width):
    page = watched_page
    open_lesson(page, live_server)
    if width < 1024:
        page.locator("summary", has_text=fa("On this page")).focus()
        page.keyboard.press("Enter")
    links = page.locator("[data-toc] a:visible")
    expect(links).to_have_count(5)
    links.nth(2).focus()
    page.keyboard.press("Enter")
    expect(page.locator(".prose h2").nth(2)).to_be_in_viewport()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def test_contents_follow_the_reader(watched_page, live_server, lesson):
    page = watched_page
    page.set_viewport_size({"width": 1440, "height": 700})
    open_lesson(page, live_server)
    current = page.locator("[data-side-column] [data-toc] a[aria-current]")
    expect(current).to_have_text("بخش 1")
    page.locator(".prose h2").nth(3).evaluate(
        "e => scrollTo(0, scrollY + e.getBoundingClientRect().top)"
    )
    expect(current).to_have_text("بخش 4")
    # The column stays in view beside the text.
    expect(current).to_be_in_viewport()
    expect(page.locator("[data-share-box]")).to_be_in_viewport()


def test_questions_with_the_keyboard(watched_page, live_server, lesson, width):
    page = watched_page
    open_lesson(page, live_server)
    questions = page.locator("[data-faq] summary")
    expect(page.get_by_text("پاسخ 1")).to_be_visible()
    expect(page.get_by_text("پاسخ 2")).to_be_hidden()
    questions.first.focus()
    page.keyboard.press("Tab")
    expect(questions.nth(1)).to_be_focused()
    page.keyboard.press("Space")
    expect(page.get_by_text("پاسخ 2")).to_be_visible()


@pytest.mark.parametrize("has_clipboard", [True, False])
def test_copy_the_link(watched_page, live_server, lesson, has_clipboard):
    page = watched_page
    if not has_clipboard:
        page.add_init_script(
            "Object.defineProperty(navigator, 'clipboard', { value: undefined });"
            "addEventListener('copy', () => (window.copied = getSelection().toString()"
            " || document.activeElement.value));"
        )
    else:
        page.context.grant_permissions(["clipboard-read", "clipboard-write"])
    open_lesson(page, live_server)
    address = page.url
    page.get_by_role("link", name=fa("Copy the link")).focus()
    page.keyboard.press("Enter")
    expect(page.locator("#copy-status")).to_have_text(fa("Copied"))
    copied = page.evaluate("navigator.clipboard?.readText() ?? window.copied")
    assert copied == page.locator("[data-copy]").get_attribute("data-copy")
    assert copied.endswith("/fa/school/lessons/sounds/")
    assert page.url == address
    # The message goes away.
    expect(page.locator("#copy-status")).to_have_text("")


def test_file_is_downloaded(watched_page, live_server, lesson):
    page = watched_page
    open_lesson(page, live_server)
    link = page.locator("[data-files] a")
    expect(link).to_have_attribute("href", re.compile(r"\.pdf$"))
    with page.expect_download() as download:
        link.click()
    assert download.value.suggested_filename.endswith(".pdf")


def test_topics_with_the_keyboard(watched_page, live_server, lesson, width):
    topics = [TopicFactory(name_fa=f"موضوع بلند شمارهٔ {number}") for number in range(5)]
    for topic in topics:
        LessonFactory(topic=topic)
    page = watched_page
    page.goto(f"{live_server.url}/fa/school/", wait_until="networkidle")
    row = page.locator("[data-topics] a")
    expect(row).to_have_count(7)
    row.first.focus()
    for _step in range(6):
        page.keyboard.press("Tab")
    expect(row.last).to_be_focused()
    expect(row.last).to_be_in_viewport(ratio=1)
    page.keyboard.press("Enter")
    page.wait_for_url("**/school/topic/**")
    expect(page.locator("[data-lessons] article")).to_have_count(1)
    # The chosen topic is the last of the row, and is still in view after the page opens.
    expect(row.last).to_have_attribute("aria-current", "page")
    expect(row.last).to_be_in_viewport(ratio=1)
    assert page.evaluate("[scrollY, document.documentElement.scrollWidth <= innerWidth]") == [
        0,
        True,
    ]


@pytest.mark.parametrize("language", ["fa", "en"])
def test_lesson_without_scripts(browser, live_server, lesson, language, width):
    context = browser.new_context(
        java_script_enabled=False, viewport={"width": width, "height": 900}
    )
    page = context.new_page()
    open_lesson(page, live_server, language)
    expect(page.locator(".prose h2")).to_have_count(5)
    expect(page.locator("article.prose p").last).to_be_visible()
    if width < 1024:
        page.locator("main details summary").first.click()
    expect(page.locator("[data-toc] a:visible")).to_have_count(5)
    if language == "fa":
        page.locator("[data-faq] summary").nth(1).click()
        expect(page.get_by_text("پاسخ 2")).to_be_visible()
        # Without the script, the copy link is a plain link to the page.
        expect(page.locator("[data-share=copy]")).to_have_attribute("href", page.url)
    context.close()


@pytest.mark.parametrize("language", ["fa", "en"])
def test_wide_diagram_opens_where_it_starts(watched_page, live_server, language):
    SiteSettings(show_school=True).save()
    default_author()
    call_command("create_sample_lessons", verbosity=0)
    Lesson.objects.update(status="published", published_at=datetime(2026, 1, 1, tzinfo=UTC))
    page = watched_page
    page.set_viewport_size({"width": 390, "height": 844})
    address = f"{live_server.url}/{language}/school/lessons/how-speech-sounds-are-made/"
    page.goto(address, wait_until="networkidle")
    diagram = page.locator(".mermaid-diagram[data-scrolls]")
    expect(diagram).to_have_count(1)
    first, last = ("شش‌ها", "بینی") if language == "fa" else ("Lungs", "Nose")
    start = diagram.locator(".node", has_text=first)
    diagram.scroll_into_view_if_needed()
    expect(start).to_be_in_viewport(ratio=0.99)
    side = start.bounding_box()["x"] - diagram.locator(".node", has_text=last).bounding_box()["x"]
    assert (side > 0) == (language == "fa")
