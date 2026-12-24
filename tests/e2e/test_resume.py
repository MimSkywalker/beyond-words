"""The résumé page in a browser: layout, difficult content, the file to download, and paper."""

import re
from io import BytesIO
from itertools import count

import pypdfium2
import pytest
from PIL import Image
from playwright.sync_api import expect

from core.demo import PHOTO_NAME, make_portrait
from core.models import SiteSettings
from resume.models import ResumeProfile
from resume.tests.factories import (
    FACTORIES,
    PDF,
    AwardFactory,
    CertificateFactory,
    EducationFactory,
    ExperienceFactory,
    SkillFactory,
    TalkFactory,
    pdf_file,
)

pytestmark = [pytest.mark.e2e, pytest.mark.django_db]

WIDTHS = [320, 390, 768, 1024, 1440]
SECTIONS = ["education", "certificates", "experience", "skills", "awards", "talks"]
TEXT_COLOR = "rgb(68, 68, 65)"
# One word that is wider than every screen, and a title of the largest length.
LONG_WORD = "Pneumonoultramicroscopicsilicovolcanoconiosis" * 4
LONG_TITLE = {
    "fa": ("بررسی پیکره‌بنیاد ساخت اطلاع در گفتار روزمره " * 5)[:195].strip(),
    "en": ("A corpus-based study of information structure in everyday speech " * 4)[:195].strip(),
}

# Texts that leave the screen, or that are cut off by the box around them.
FIND_CUT_TEXT = """() => [...document.querySelectorAll("main *")].filter((element) => {
    if (!element.checkVisibility() || element.closest(".sr-only")) return false;
    const outer = element.closest(".card, .label, .button") ?? document.body;
    const box = outer.getBoundingClientRect();
    return [...element.childNodes].some((node) => {
        if (node.nodeType !== Node.TEXT_NODE || !node.data.trim()) return false;
        const range = document.createRange();
        range.selectNodeContents(node);
        const text = range.getBoundingClientRect();
        const [left, right] = [Math.max(0, box.left), Math.min(innerWidth, box.right)];
        return text.left < left - 1 || text.right > right + 1;
    });
}).map((element) => element.outerHTML.slice(0, 120))"""


@pytest.fixture(autouse=True)
def site(uploaded_files):
    settings = SiteSettings(show_resume=True, site_name_fa="نام نمونه", site_name_en="Sample Name")
    settings.save()
    return settings


@pytest.fixture(params=["fa", "en"])
def language(request):
    return request.param


@pytest.fixture
def open_resume(watched_page, live_server):
    def run(language):
        watched_page.goto(f"{live_server.url}/{language}/resume/", wait_until="networkidle")
        return watched_page

    return run


def fill(number=2):
    """Save some items of every kind, an introduction and both files."""
    for factory in FACTORIES:
        factory.create_batch(number)
    SkillFactory.create_batch(number, language=True)
    TalkFactory(url="https://example.com/talk", month_jalali=8, month_gregorian=11)
    ResumeProfile(
        intro_fa="معرفی نمونه. " * 5,
        intro_en="Sample introduction. " * 5,
        pdf_fa=pdf_file("fa.pdf"),
        pdf_en=pdf_file("en.pdf"),
    ).save()


def section_names(page):
    return page.locator("[data-section]").evaluate_all("all => all.map(e => e.dataset.section)")


def box(locator):
    return locator.evaluate("e => e.getBoundingClientRect().toJSON()")


def start_of(locator, language):
    """Return the place where a line starts, counted from the start side of the page."""
    rect = box(locator)
    return rect["left"] if language == "en" else locator.page.viewport_size["width"] - rect["right"]


def assert_fits(page, widths=WIDTHS):
    for width in widths:
        page.set_viewport_size({"width": width, "height": 900})
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), width
        assert page.evaluate(FIND_CUT_TEXT) == [], width
        # A date is always in one line.
        lines = page.locator("[data-date]").evaluate_all(
            """all => all.map((date) => {
                const range = document.createRange();
                range.selectNodeContents(date);
                return new Set([...range.getClientRects()].map((r) => Math.round(r.top))).size;
            })"""
        )
        assert set(lines) <= {1}, width


# Layout


def test_layout(open_resume, width, language, assert_no_green):
    fill()
    page = open_resume(language)
    assert section_names(page) == SECTIONS
    assert_no_green(page)
    # Half gray on white: #DFE2E5, without the green shade that the page background would add.
    band = Image.open(BytesIO(page.locator("[data-band]").screenshot())).convert("RGB")
    assert band.getpixel((width // 2, 5)) == (0xDF, 0xE2, 0xE5)
    is_wide = width == 1440
    if is_wide:
        assert box(page.locator("[data-band]"))["height"] == 400
    for section in page.locator("[data-section]").all():
        title = section.get_by_role("heading", level=2)
        content = section.locator("> :last-child")
        if is_wide:
            # Two columns of 300 and 932 pixels, 60 pixels apart.
            assert start_of(title, language) == 74
            assert start_of(content, language) == 74 + 300 + 60
            assert box(content)["width"] == 932
        else:
            assert start_of(title, language) == start_of(content, language) == 20
            assert box(title)["bottom"] < box(content)["top"]

    # The date is at the end of the line of the title, or under the title.
    item = page.locator("[data-section=experience] li").first
    title, date = box(item.locator("h3")), box(item.locator("[data-date]"))
    label = box(item.locator(".label"))
    if is_wide:
        assert abs(title["top"] - date["top"]) < 3
        assert (date["right"] == 1366) if language == "en" else (date["left"] == 74)
    else:
        assert date["top"] >= title["bottom"]
        assert abs((label["top"] + label["bottom"]) - (date["top"] + date["bottom"])) < 3


def test_line_only_between_sections_and_dots(open_resume, language):
    """The empty sections in between leave no line, and one item has no line of time."""
    EducationFactory()
    AwardFactory()
    TalkFactory.create_batch(3)
    page = open_resume(language)
    assert section_names(page) == ["education", "awards", "talks"]
    borders = page.locator("[data-section]").evaluate_all(
        "all => all.map(e => getComputedStyle(e).borderTopWidth)"
    )
    assert borders == ["0px", "1px", "1px"]
    lines = page.locator(".timeline > li").evaluate_all(
        "all => all.map(e => getComputedStyle(e, '::after').content !== 'none')"
    )
    assert lines == [False, True, True, False]


# Difficult content, at every width


def test_very_long_titles(open_resume, language):
    title = LONG_TITLE[language]
    for text in [title, LONG_WORD]:
        both = {"fa": text, "en": text}

        def texts(*names, both=both):
            return {f"{name}_{key}": value for name in names for key, value in both.items()}

        EducationFactory(**texts("field_of_study", "university", "faculty", "thesis_title"))
        CertificateFactory(**texts("name", "institution"))
        ExperienceFactory(**texts("title", "place", "description"))
        short = {key: value[:100] for key, value in both.items()}
        SkillFactory(**texts("name", both=short))
        SkillFactory(language=True, level="reading", **texts("name", both=short))
        AwardFactory(**texts("title", "awarding_body"))
        TalkFactory(url="https://example.com/talk", **texts("title", "event"))
    ResumeProfile(intro_fa=LONG_WORD, intro_en=LONG_WORD, pdf_fa=pdf_file()).save()
    assert_fits(open_resume(language))


def test_one_item_in_each_section(open_resume, language):
    for factory in FACTORIES:
        factory()
    page = open_resume(language)
    assert section_names(page) == SECTIONS
    assert_fits(page)


def test_many_skills(open_resume, language):
    for number in range(60):
        SkillFactory(
            name_fa=f"مهارت {number} " + "نمونه " * (number % 4), name_en=f"Skill {number}"
        )
    page = open_resume(language)
    labels = page.locator(".label")
    expect(labels).to_have_count(60)
    assert_fits(page)
    # They flow to many lines.
    assert len(set(labels.evaluate_all("all => all.map(e => e.offsetTop)"))) > 3


def test_missing_optional_fields(open_resume, language):
    EducationFactory(faculty_fa="", faculty_en="", thesis_title_fa="", thesis_title_en="")
    ExperienceFactory(description_fa="", description_en="")
    SkillFactory(language=True, level="")
    TalkFactory(location_fa="", location_en="")
    page = open_resume(language)
    assert_fits(page)
    main = page.locator("main")
    expect(main).not_to_contain_text("None")
    # No empty line stays behind.
    assert (
        main.locator("p, li, h3").evaluate_all("all => all.filter(e => !e.innerText.trim())") == []
    )
    expect(main.locator("a")).to_have_count(0)


@pytest.mark.parametrize("has_pdf", [True, False], ids=["pdf", "no pdf"])
@pytest.mark.parametrize("has_intro", [True, False], ids=["intro", "no intro"])
def test_band_with_missing_parts(open_resume, language, has_intro, has_pdf):
    EducationFactory()
    text = "Sample introduction. " * 8 if has_intro else ""
    file = {"pdf_fa": pdf_file(), "pdf_en": pdf_file()} if has_pdf else {}
    ResumeProfile(intro_fa=text, intro_en=text, **file).save()
    page = open_resume(language)
    expect(page.locator("[data-intro]")).to_have_count(int(has_intro))
    expect(page.locator("main a[download]")).to_have_count(int(has_pdf))
    band = page.locator("[data-band]")
    for width in WIDTHS:
        assert_fits(page, [width])
        portrait = box(page.locator("[data-initial]"))
        outer = box(band)
        # The portrait is complete, and no text of the band runs into it.
        assert outer["top"] <= portrait["top"]
        assert portrait["bottom"] <= outer["bottom"], width
        for name in ["h1", "[data-intro]", "a"]:
            for part in band.locator(name).all():
                rect = part.evaluate(
                    "e => { const r = document.createRange(); r.selectNodeContents(e);"
                    " return r.getBoundingClientRect().toJSON(); }"
                )
                assert (
                    rect["right"] <= portrait["left"]
                    or rect["left"] >= portrait["right"]
                    or rect["top"] >= portrait["bottom"]
                ), (width, name)


@pytest.mark.parametrize("has_pdf", [True, False], ids=["pdf", "no pdf"])
def test_english_page_with_nothing_translated(open_resume, has_pdf):
    for factory in FACTORIES:
        factory(**{f"{factory._meta.model.required_texts[0]}_en": ""})
    ResumeProfile(intro_fa="معرفی", **({"pdf_fa": pdf_file()} if has_pdf else {})).save()
    page = open_resume("en")
    assert section_names(page) == []
    expect(page.locator("main :is(h1, h2, h3)")).to_have_text(["Résumé"])
    expect(page.locator("main a")).to_have_count(int(has_pdf))
    assert not re.search("[\u0600-\u06ff]", page.locator("main").inner_text())
    assert_fits(page)


# The file and the portrait


def test_download(open_resume, width, language):
    fill()
    page = open_resume(language)
    with page.expect_download() as download:
        page.locator("main a[download]").click()
    assert download.value.suggested_filename == f"{language}.pdf"
    assert download.value.path().read_bytes() == PDF


def test_label_of_the_persian_file_fits(open_resume):
    ResumeProfile(pdf_fa=pdf_file("fa.pdf")).save()
    page = open_resume("en")
    button = page.get_by_role("link", name="Download résumé (PDF, in Persian)")
    expect(button).to_have_attribute("hreflang", "fa")
    assert_fits(page)
    for width in [1440, 390]:
        page.set_viewport_size({"width": width, "height": 900})
        # One line of text.
        assert box(button)["height"] == 56
    page.goto(page.url.replace("/en/", "/fa/"))
    expect(page.locator("main a[download]")).not_to_contain_text("فارسی")


def test_photo_or_letter(open_resume, site, width, language):
    page = open_resume(language)
    name = {"fa": "نام نمونه", "en": "Sample Name"}[language]
    circle = page.locator("[data-portrait] > div")
    size = 240 if width == 1440 else 112
    letter = page.locator("[data-initial]")
    expect(letter).to_have_text(name[0])
    expect(letter).to_have_attribute("aria-hidden", "true")
    assert (box(circle)["width"], box(circle)["height"]) == (size, size)

    site.photo.save(PHOTO_NAME, make_portrait())
    page = open_resume(language)
    photo = page.get_by_role("img", name=name)
    expect(photo).to_have_js_property("naturalWidth", 800)
    assert (box(photo)["width"], box(photo)["height"]) == (size, size)
    expect(circle).to_have_css("border-radius", re.compile(r"\d{3,}"))
    expect(letter).to_have_count(0)


# Accessibility


def test_headings_names_and_focus(open_resume, language):
    fill()
    page = open_resume(language)
    levels = page.locator("main :is(h1, h2, h3, h4)").evaluate_all(
        "all => all.map(e => Number(e.tagName[1]))"
    )
    assert levels[0] == 1
    assert levels.count(1) == 1
    assert all(after <= before + 1 for before, after in zip(levels, levels[1:], strict=False))
    assert page.locator("main svg:not([aria-hidden=true])").count() == 0

    # The name of the link says which talk it is, and starts with the visible text.
    talk = {"fa": "سخنرانی نمونه", "en": "Sample Talk"}[language]
    link = page.locator("[data-section=talks] a")
    expect(link).to_have_accessible_name(re.compile(f"^\\S.*: {talk}$"))
    for target in [page.locator("main a[download]"), link]:
        for _press in range(30):
            page.keyboard.press("Tab")
            if target.evaluate("e => e === document.activeElement"):
                break
        expect(target).to_be_focused()
        expect(target).to_have_css("outline", f"2px solid {TEXT_COLOR}")
        expect(target).to_have_css("outline-offset", "3px")


# Paper

# Give each title, the first item under it, and both ends of each item a word that is only there.
# Only letters: digits in Persian text come out of a PDF in another order.
ADD_MARKS = """() => {
    const word = (kind, n) => `Q${kind}${String.fromCharCode(65 + n / 26, 65 + n % 26)}Q`;
    const add = (element, text) => {
        const mark = document.createElement("bdi");
        mark.dir = "ltr";
        mark.style.fontFamily = "monospace";
        mark.textContent = text;
        element.append(" ", mark);
    };
    const titles = [...document.querySelectorAll(".resume-title h2, .resume-group")];
    titles.forEach((title, n) => {
        const before = title.matches("h2") ? title.parentElement : title;
        const list = before.nextElementSibling;
        const item = list.matches("ul") ? list.firstElementChild : list.querySelector("li");
        add(title, word("T", n));
        add(item.querySelector("h3, span"), word("F", n));
    });
    const items = [...document.querySelectorAll("[data-section] li:has(h3)")];
    items.forEach((item, n) => {
        const lines = item.querySelectorAll("h3, p");
        add(lines[0], word("S", n));
        add(lines[lines.length - 1], word("E", n));
    });
    const pairs = (size, first, second) =>
        Array.from({length: size}, (_, n) => [word(first, n), word(second, n)]);
    return [pairs(titles.length, "T", "F"), pairs(items.length, "S", "E")];
}"""


def print_page(page):
    return pypdfium2.PdfDocument(page.pdf(prefer_css_page_size=True))


def read_pages(pdf):
    return [re.sub(r"\s", "", sheet.get_textpage().get_text_range()) for sheet in pdf]


def assert_kept_together(sheets, pairs):
    for first, second in pairs:
        places = [[i for i, text in enumerate(sheets) if word in text] for word in (first, second)]
        assert [len(found) for found in places] == [1, 1], (first, second)
        assert places[0] == places[1], (first, second)


def test_paper_shows_only_the_content(open_resume, site, language):
    fill()
    site.email = "sample@example.org"
    site.phone = "+98 000"
    site.save()
    page = open_resume(language)
    expect(page.locator("[data-print-name]")).to_be_hidden()
    # The link of the talk is only for the screen.
    event_link = page.locator("[data-section=talks] a")
    expect(event_link).to_be_visible()
    pdf = print_page(page)
    # A4, in points.
    assert {tuple(round(side) for side in sheet.get_size()) for sheet in pdf} == {(595, 842)}
    text = "".join(read_pages(pdf))
    assert "example" not in text
    assert "Vieweventpage" not in text
    assert "000" not in text

    page.emulate_media(media="print")
    expect(event_link).to_be_hidden()
    expect(page.locator("[data-print-name]")).to_be_visible()
    expect(page.locator("[data-print-name]")).to_have_text(
        {"fa": "نام نمونه", "en": "Sample Name"}[language]
    )
    for hidden in [
        "body > header",
        "body > footer",
        ".button",
        ".language-switch",
        "[data-portrait]",
    ]:
        for part in page.locator(hidden).all():
            expect(part).to_be_hidden()
    # A printer without colors: dark text, and labels with a line around them.
    texts = page.locator("main :is(h1, h2, h3, p, span, a):visible")
    assert set(texts.evaluate_all("all => all.map(e => getComputedStyle(e).color)")) == {TEXT_COLOR}
    label = page.locator(".label").first
    expect(label).to_have_css("border-style", "solid")
    expect(label).to_have_css("border-color", TEXT_COLOR)
    # In points, with the zoom of the page.
    sizes = texts.evaluate_all(
        "all => all.map(e => parseFloat(getComputedStyle(e).fontSize) * e.currentCSSZoom * 0.75)"
    )
    assert min(sizes) >= 10


def test_photo_is_on_paper(open_resume, site):
    site.photo.save(PHOTO_NAME, make_portrait())
    page = open_resume("en")
    page.emulate_media(media="print")
    expect(page.get_by_role("img", name="Sample Name")).to_be_visible()


def test_no_item_is_split_on_paper(open_resume, language):
    numbers = count()
    for factory in FACTORIES:
        for _item in range(9):
            size = next(numbers) % 5
            field = factory._meta.model.required_texts[-1]
            texts = {"fa": "متن نمونه " * (4 * size + 1), "en": "Text " * (6 * size + 1)}
            factory(**{f"{field}_{key}": text[:99] for key, text in texts.items()})
    SkillFactory.create_batch(9, language=True)
    page = open_resume(language)
    titles, items = page.evaluate(ADD_MARKS)
    assert (len(titles), len(items)) == (8, 45)
    # Other places on the paper, because a break is only wrong at some of them.
    for space in range(0, 900, 60):
        page.locator("[data-band]").evaluate(
            "(e, size) => e.style.marginBottom = `${size}px`", space
        )
        sheets = read_pages(print_page(page))
        assert len(sheets) > 2
        assert_kept_together(sheets, titles + items)


def test_title_of_the_cards_stays_with_them_on_paper(open_resume, language):
    """Chromium leaves the title behind when cards of different heights almost fill the page."""
    EducationFactory.create_batch(2)
    CertificateFactory(name_fa="کارگاه نمونه " * 5, name_en="Sample Workshop " * 4)
    CertificateFactory.create_batch(2)
    page = open_resume(language)
    titles, items = page.evaluate(ADD_MARKS)
    for space in range(400, 720, 10):
        page.locator("[data-band]").evaluate(
            "(e, size) => e.style.marginBottom = `${size}px`", space
        )
        assert_kept_together(read_pages(print_page(page)), titles + items)
