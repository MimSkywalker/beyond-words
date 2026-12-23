"""Wide tables, code, formulas and diagrams: they scroll, and the reader can see that they do."""

import pytest
from playwright.sync_api import expect

from core.models import SiteSettings
from tests.testapp.factories import ArticleFactory
from tests.utils import fa

from .test_content import open_text, wait_for_diagrams
from .test_editor import open_editor, preview, write

pytestmark = [pytest.mark.e2e, pytest.mark.urls("tests.testapp.root_urls")]

OUTLINE = "2px solid rgb(68, 68, 65)"
WIDTHS = [320, 390, 768, 1440]


def make_table(*rows):
    head, *body = [f"| {' | '.join(row)} |" for row in rows]
    return "\n".join([head, "|---" * len(rows[0]) + "|", *body])


TABLES = {
    "fa": make_table(
        ["زبان", "خانواده", "شاخه", "گویشوران", "ترتیب واژه‌ها", "حالت", "جنس", "خط"]
        + ["واکه", "هجا", "نمونه", "ترجمه"],
        ["فارسی", "هندواروپایی", "ایرانی", "حدود ۸۰ میلیون نفر", "فاعل، مفعول، فعل", "ندارد"]
        + ["ندارد", "فارسی", "۶", "CV(CC)", "کتاب را به دوستم دادم", "I gave my friend the book"],
    ),
    "en": make_table(
        ["Language", "Family", "Branch", "Speakers", "Word order", "Case", "Gender", "Script"]
        + ["Vowels", "Syllable", "Example", "Translation"],
        ["Persian", "Indo-European", "Iranian", "about 80 million people", "subject, object, verb"]
        + ["none", "none", "Persian", "6", "CV(CC)", "ketâb râ be dustam dâdam"]
        + ["I gave the book to my friend"],
    ),
}
SMALL = {
    "fa": make_table(["واکه", "جایگاه", "نمونه"], ["/i/", "پیشین", "سیب"], ["/ɒ/", "پسین", "باد"]),
    "en": make_table(
        ["Vowel", "Place", "Example"], ["/i/", "front", "see"], ["/ɒ/", "back", "hot"]
    ),
}
SUM = "+".join(f"a_{{{number}}}" for number in range(40))
CHAIN = "\n".join(f"    A{number}[Word] --> A{number + 1}[Word]" for number in range(14))
OTHERS = f"""
```
{"phoneme = 1; " * 20}
```

$$
{SUM}
$$

Text $\\underbrace{{{SUM}}}_n$ and $x$.

```mermaid
flowchart LR
{CHAIN}
```
"""

# How far the fade reaches on each side, and how much is hidden there.
FADES = """(box) => {
    const style = getComputedStyle(box.firstElementChild);
    const hidden = box.scrollWidth - box.clientWidth;
    const isRtl = getComputedStyle(box).direction === "rtl";
    const left = isRtl ? hidden + box.scrollLeft : box.scrollLeft;
    return {
        masked: style.maskImage.startsWith("linear-gradient"),
        fades: ["--fade-start", "--fade-end"]
            .map((name) => parseFloat(style.getPropertyValue(name))),
        hidden: [left, hidden - left],
    };
}"""
# Scroll to a part of the way, from the start of the text (0) to its end (1).
SCROLL = """(box, part) => new Promise((resolve) => {
    const sign = getComputedStyle(box).direction === "rtl" ? -1 : 1;
    box.scrollLeft = sign * part * (box.scrollWidth - box.clientWidth);
    requestAnimationFrame(() => requestAnimationFrame(resolve));
})"""
LAST_CELL_IS_IN_VIEW = """(box) => {
    const outer = box.getBoundingClientRect();
    return [...box.querySelectorAll("tr > :last-child")].every((cell) => {
        const { left, right } = cell.getBoundingClientRect();
        return left >= outer.left - 1 && right <= outer.right + 1;
    });
}"""
# The cells that break their text although their column is narrower than about two words.
SQUEEZED = """(box) => [...box.querySelectorAll("th, td")].filter((cell) => {
    const range = document.createRange();
    range.selectNodeContents(cell);
    const style = getComputedStyle(cell);
    const room = cell.clientWidth - parseFloat(style.paddingLeft) - parseFloat(style.paddingRight);
    return range.getBoundingClientRect().height > 1.5 * parseFloat(style.lineHeight) && room < 91;
}).map((cell) => cell.textContent)"""


@pytest.fixture(autouse=True)
def journal_is_on(db):
    SiteSettings(show_journal=True).save()


def translated(text, language):
    return fa(text) if language == "fa" else text


def check_fades(box):
    """The fade is only on a side with more content, at the start, in the middle, at the end."""
    is_rtl = box.evaluate("(box) => getComputedStyle(box).direction === 'rtl'")
    for part, expected in [(0, [0, 40]), (0.5, [40, 40]), (1, [40, 0])]:
        box.evaluate(SCROLL, part)
        state = box.evaluate(FADES)
        assert state["masked"]
        assert state["fades"] == (expected[::-1] if is_rtl else expected), state
        assert [hidden > 1 for hidden in state["hidden"]] == [fade > 0 for fade in state["fades"]]
    box.evaluate(SCROLL, 0)


def tab_to(page, box):
    box.focus()
    page.keyboard.press("Shift+Tab")
    page.keyboard.press("Tab")
    expect(box).to_be_focused()
    expect(box).to_have_css("outline", OUTLINE)


def reach_the_end_with_the_keyboard(page, box):
    is_rtl = box.evaluate("(box) => getComputedStyle(box).direction === 'rtl'")
    for _press in range(100):
        if box.evaluate(
            "(box) => box.scrollWidth - box.clientWidth - Math.abs(box.scrollLeft) < 1"
        ):
            return
        page.keyboard.press("ArrowLeft" if is_rtl else "ArrowRight")
        page.wait_for_timeout(20)
    raise AssertionError("The keyboard does not reach the end of the box.")


@pytest.mark.parametrize("size", WIDTHS)
@pytest.mark.parametrize("language", ["fa", "en"])
def test_table_with_twelve_columns(watched_page, live_server, language, size):
    page = watched_page
    page.set_viewport_size({"width": size, "height": 900})
    open_text(page, live_server.url, TABLES[language], language)
    name = translated("Table, can be scrolled", language)
    box = page.get_by_role("group", name=name)
    expect(box).to_have_count(1)
    assert box.evaluate(SQUEEZED) == []
    check_fades(box)

    assert not box.evaluate(LAST_CELL_IS_IN_VIEW)
    tab_to(page, box)
    reach_the_end_with_the_keyboard(page, box)
    assert box.evaluate(LAST_CELL_IS_IN_VIEW)
    # The page itself never moves sideways.
    assert page.evaluate("document.documentElement.scrollWidth") == size
    page.evaluate("scrollTo(500, 0)")
    assert page.evaluate("scrollX") == 0


@pytest.mark.parametrize("language", ["fa", "en"])
def test_other_boxes(watched_page, live_server, language, assert_no_green):
    page = watched_page
    page.set_viewport_size({"width": 390, "height": 900})
    open_text(page, live_server.url, OTHERS, language)
    wait_for_diagrams(page)
    boxes = page.locator("[data-scrolls]")
    expect(boxes).to_have_count(4)
    names = ["Code", "Formula", "Formula", "Diagram"]
    for box, name in zip(boxes.all(), names, strict=True):
        label = translated(f"{name}, can be scrolled", language)
        expect(box).to_have_accessible_name(label)
        expect(box).to_have_css("scrollbar-width", "thin")
        check_fades(box)
        tab_to(page, box)
        reach_the_end_with_the_keyboard(page, box)
    # A short formula is not a stop for the Tab key.
    expect(page.locator(".math-inline").last).not_to_have_attribute("tabindex", "0")
    assert_no_green(page)
    assert page.evaluate("document.documentElement.scrollWidth") == 390


CELLS = """() => [...document.querySelectorAll(".table-box, th, td")].map((part) => {
    const { x, y, width, height } = part.getBoundingClientRect();
    return [x, y, width, height];
})"""


@pytest.mark.parametrize("language", ["fa", "en"])
def test_small_table_looks_the_same_as_without_the_script(page, live_server, language):
    page.route("**/scroll-boxes*.js", lambda route: route.fulfill(body=""))
    open_text(page, live_server.url, SMALL[language], language)
    before = {}
    for size in WIDTHS:
        page.set_viewport_size({"width": size, "height": 900})
        before[size] = page.evaluate(CELLS)
    page.unroute_all()
    page.reload(wait_until="networkidle")
    for size in WIDTHS:
        page.set_viewport_size({"width": size, "height": 900})
        assert page.evaluate(CELLS) == before[size]
        expect(page.locator("[data-scrolls], .prose [tabindex]")).to_have_count(0)
    expect(page.locator(".prose table")).to_have_css("mask-image", "none")


def test_box_that_fits_again_is_a_normal_box(watched_page, live_server):
    page = watched_page
    sentence = "هر زبان چند صدای معناساز دارد"
    open_text(page, live_server.url, make_table(["یک", "دو", "سه", "چهار"], [sentence] * 4))
    box = page.locator(".table-box")
    for size, scrolls in [(1440, False), (320, True), (1440, False), (390, True)]:
        page.set_viewport_size({"width": size, "height": 900})
        expect(page.locator("[data-scrolls]")).to_have_count(int(scrolls))
        assert (box.get_attribute("tabindex") == "0") is scrolls
        assert (box.get_attribute("aria-label") is not None) is scrolls
    # The columns that were widened for the small screen are as before.
    page.set_viewport_size({"width": 1440, "height": 900})
    expect(page.locator("[data-scrolls]")).to_have_count(0)
    after = page.evaluate(CELLS)
    page.reload(wait_until="networkidle")
    assert page.evaluate(CELLS) == after


def test_table_in_a_closed_callout(watched_page, live_server):
    page = watched_page
    page.set_viewport_size({"width": 390, "height": 900})
    text = "> [!example]- پاسخ\n" + "\n".join(f"> {line}" for line in TABLES["fa"].splitlines())
    open_text(page, live_server.url, text)
    # The Tab key does not stop at a box that nobody can see.
    page.locator("summary").focus()
    page.keyboard.press("Tab")
    assert page.evaluate("document.activeElement.closest('.prose')") is None
    page.locator("summary").click()
    box = page.locator(".table-box[data-scrolls]")
    expect(box).to_be_visible()
    assert box.evaluate(SQUEEZED) == []
    check_fades(box)


@pytest.mark.parametrize("language", ["fa", "en"])
def test_live_preview_has_the_same_boxes(admin_page, live_server, language):
    page = admin_page
    article = ArticleFactory(show_in_english=True, body_md_fa="x", body_md_en="x")
    editor = open_editor(page, live_server, article, language)
    write(page, editor, f"\n\n{TABLES[language]}\n{OTHERS}")
    frame = preview(editor)
    boxes = frame.locator("[data-scrolls]")
    expect(boxes).to_have_count(5)
    table = boxes.first
    expect(table).to_have_accessible_name(translated("Table, can be scrolled", language))
    assert table.evaluate(SQUEEZED) == []
    for box in boxes.all():
        check_fades(box)
    # The editor around the preview uses the Tab key itself.
    table.focus()
    reach_the_end_with_the_keyboard(page, table)
    assert table.evaluate(LAST_CELL_IS_IN_VIEW)
    assert frame.locator("html").evaluate("(html) => html.scrollWidth <= innerWidth")
