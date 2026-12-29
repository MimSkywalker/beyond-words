"""What only a browser can show about the school page and the page of a lesson."""

import re
from datetime import UTC, datetime

import pytest
from django.core.management import call_command
from playwright.sync_api import expect

from core.models import SiteSettings
from resume.tests.factories import pdf_file
from school.models import Lesson, LessonAttachment
from school.tests.factories import (
    FAQFactory,
    LessonFactory,
    TopicFactory,
    default_author,
    image_file,
)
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


LONG_BODY = "\n\n".join(
    f"{'###' if number % 3 == 0 else '##'} بخش شمارهٔ {number}\n\n{PARAGRAPH}"
    for number in range(1, 25)
)

# Everything about the column at one place of the page.
READ_COLUMN = """() => {
    const box = (selector) => {
        const {top, bottom, left, right} = document.querySelector(selector).getBoundingClientRect();
        return {top, bottom, left, right};
    };
    return {
        height: innerHeight,
        column: box("[data-side-column]"),
        list: box("[data-side-column] [data-toc]"),
        current: box("[data-side-column] [aria-current]"),
        share: box("[data-share-box]"),
        stats: box("[data-side-column] dl"),
        name: document.querySelector("[data-side-column] [aria-current]").textContent,
        text: box("article.prose"),
        author: box("[data-author]"),
        next: box("a[rel=prev]"),
        band: box("[data-band]"),
        related: box("[data-related]"),
    };
}"""


@pytest.mark.parametrize("language", ["fa", "en"])
@pytest.mark.parametrize("size", [(1440, 900), (1280, 650)], ids=["large", "low"])
def test_column_of_a_long_lesson(watched_page, live_server, lesson, size, language):
    english = LONG_BODY.replace("بخش شمارهٔ", "Section number")
    Lesson.objects.filter(pk=lesson.pk).delete()
    for slug, month in [("older", 1), ("sounds", 2)]:
        LessonFactory(
            slug=slug,
            topic=lesson.topic,
            body_md_fa=LONG_BODY,
            body_md_en=english,
            show_in_english=True,
            published_at=datetime(2026, month, 1, tzinfo=UTC),
        )
    page = watched_page
    page.set_viewport_size({"width": size[0], "height": size[1]})
    open_lesson(page, live_server, language)
    page.evaluate("document.fonts.ready")
    end = page.evaluate("document.documentElement.scrollHeight - innerHeight")
    names, tops = [], []
    for place in range(0, end, 90):
        page.evaluate(
            """place => new Promise((done) => {
                scrollTo(0, place);
                requestAnimationFrame(() => requestAnimationFrame(done));
            })""",
            place,
        )
        now = page.evaluate(READ_COLUMN)
        column = now["column"]
        # The boxes are under each other and nothing of them is outside the column.
        assert column["bottom"] - column["top"] <= now["height"] - 48 + 0.5
        assert now["list"]["bottom"] <= now["stats"]["top"] < now["stats"]["bottom"]
        assert now["stats"]["bottom"] <= now["share"]["top"]
        assert now["share"]["bottom"] <= column["bottom"] + 0.5
        # The section that is being read is inside the list.
        assert now["list"]["top"] - 0.5 <= now["current"]["top"]
        assert now["current"]["bottom"] <= now["list"]["bottom"] + 0.5
        # The column is beside the text and the author, and between the band and the next part.
        for part in ["text", "author", "next"]:
            is_beside = column["left"] >= now[part]["right"] or column["right"] <= now[part]["left"]
            assert is_beside, part
        assert now["band"]["bottom"] <= column["top"]
        assert column["bottom"] <= now["related"]["top"]
        # It never moves faster than the page, and never back.
        if tops:
            assert -0.6 <= tops[-1] - column["top"] <= 90.6
        tops.append(column["top"])
        if now["name"] not in names:
            names.append(now["name"])
    assert len(names) >= 23
    # Between the band and the end of the lesson it stays at one place.
    assert sum(abs(top - 24) < 0.6 for top in tops) > len(tops) * 0.75


@pytest.mark.parametrize("language", ["fa", "en"])
@pytest.mark.parametrize("window", [1440, 1280, 1279, 1024, 768, 390])
def test_cover_beside_or_under_a_long_title(watched_page, live_server, lesson, window, language):
    lesson.title_fa = (
        "آواهای زبان فارسی چگونه در دستگاه گفتار ساخته می‌شوند و چه چیز آن‌ها را جدا می‌کند؟"
    )
    lesson.title_en = "How the Sounds of Persian Are Made and Kept Apart in the Vocal Tract"
    lesson.summary_fa = "نگاهی به راه هوا، از شش‌ها تا لب‌ها، و کار هر اندام در ساختن آواها."
    lesson.summary_en = "The path of the air from the lungs to the lips, and what each organ does."
    lesson.cover = image_file()
    lesson.save()
    page = watched_page
    page.set_viewport_size({"width": window, "height": 1000})
    open_lesson(page, live_server, language)
    page.evaluate("document.fonts.ready")
    cover = page.locator("img[data-cover]").bounding_box()
    band = page.locator("[data-band]").bounding_box()
    block = page.locator("[data-beside-cover]").bounding_box()
    space = page.locator("article.prose").evaluate(
        "e => parseFloat(getComputedStyle(e.closest('.site-container')).paddingLeft)"
    )
    full = window - 2 * space
    above = cover["y"] - band["y"]
    below = band["y"] + band["height"] - cover["y"] - cover["height"]
    if window >= 1280:
        assert cover["width"] / full == pytest.approx(0.55, abs=0.005)
        # Beside each other, on the side where the text ends.
        assert (cover["x"] < block["x"]) == (language == "fa")
        middle = [box["y"] + box["height"] / 2 for box in [cover, block]]
        assert middle[0] == pytest.approx(middle[1], abs=1)
        assert above == pytest.approx(below, abs=1)
        # The band is hardly higher than the picture, even with three lines.
        assert 47 <= above <= 90
        lines = page.locator("h1").evaluate(
            """e => {
                const range = document.createRange();
                range.selectNodeContents(e.firstChild);
                return new Set([...range.getClientRects()].map((line) => line.top)).size;
            }"""
        )
        assert lines == 3
    else:
        assert cover["width"] == pytest.approx(full, abs=1)
        assert cover["y"] >= block["y"] + block["height"] + 20
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


@pytest.mark.parametrize("size", [(2000, 500), (900, 900), (600, 1800)], ids=str)
def test_cover_is_cut_as_on_the_cards(watched_page, live_server, lesson, width, size):
    lesson.cover = image_file(size)
    lesson.save()
    page = watched_page
    for path, cover in [("lessons/sounds/", "img[data-cover]"), ("", "[data-lessons] img")]:
        page.goto(f"{live_server.url}/fa/school/{path}", wait_until="networkidle")
        expect(page.locator(cover)).to_have_js_property("naturalWidth", size[0])
        shown = page.locator(cover).bounding_box()
        assert shown["width"] / shown["height"] == pytest.approx(400 / 204, abs=0.01)
