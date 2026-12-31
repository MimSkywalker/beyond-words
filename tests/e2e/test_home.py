"""The look of the homepage: the main part with its drawing, and the parts below it."""

from io import BytesIO

import pytest
from PIL import Image
from playwright.sync_api import expect

from core.models import Author, SiteSettings
from school.models import Episode
from school.tests.factories import EpisodeFactory, LessonFactory, default_author
from tests.utils import fa

pytestmark = [pytest.mark.e2e, pytest.mark.django_db]

ORANGE, TEXT = "rgb(240, 128, 60)", "rgb(68, 68, 65)"
LANGUAGES = pytest.mark.parametrize("language", ["fa", "en"])


@pytest.fixture
def site():
    default_author()
    Author.objects.update(
        name_fa="فاطمه نمونه", name_en="Fateme Sample", role_fa="پژوهشگر", role_en="Researcher"
    )
    LessonFactory.create_batch(3, translated=True)
    for number in [1, 2, 3]:
        EpisodeFactory(number=number, translated=True)
    settings = SiteSettings(
        show_school=True,
        show_resume=True,
        hero_title_fa="زبان، ==بیش== از واژه‌هاست.",
        hero_title_en="Language is ==more== than words.",
        hero_subtitle_fa="پلی میان ذهن‌ها، آینهٔ فرهنگ و پنجره‌ای رو به جهان.",
        hero_subtitle_en="A bridge between minds, a mirror of culture, and a window to the world.",
    )
    settings.save()
    return settings


@pytest.fixture
def open_home(site, watched_page, live_server):
    def run(language, width, **changes):
        for name, value in changes.items():
            setattr(site, name, value)
        site.save()
        watched_page.set_viewport_size({"width": width, "height": 900})
        watched_page.goto(f"{live_server.url}/{language}/", wait_until="networkidle")
        return watched_page

    return run


def bottom(box):
    return box["y"] + box["height"]


@LANGUAGES
def test_main_sentence(open_home, language):
    page = open_home(language, 1440)
    title, word = page.locator("h1"), page.locator("h1 em")
    expect(word).to_have_css("color", ORANGE)
    expect(word).to_have_css("font-style", "italic" if language == "en" else "normal")
    expect(title).to_have_css("font-weight", "500" if language == "en" else "700")
    # The font files of these weights came from our site. "watched_page" allows no other site.
    fonts = page.evaluate(
        """() => [...document.fonts].filter((font) => font.status === "loaded")
            .map((font) => [font.family.replaceAll('"', ""), font.weight, font.style].join(" "))"""
    )
    if language == "en":
        assert {"EB Garamond 400 800 normal", "EB Garamond 400 800 italic"} <= set(fonts)
    else:
        assert "Shabnam 700 normal" in fonts
    # The short line is under the subtitle, and not under the title.
    assert title.evaluate("(element) => getComputedStyle(element, '::after').content") == "none"
    parts = [page.locator(name) for name in ["h1", ".hero-subtitle", ".hero-line", ".hero a"]]
    boxes = [part.bounding_box() for part in parts]
    for upper, lower in zip(boxes, boxes[1:], strict=False):
        assert bottom(upper) < lower["y"]
    expect(parts[2]).to_have_css("background-color", ORANGE)


@pytest.mark.parametrize(
    "width", [320, 390, 430, 600, 640, 700, 764, 768, 820, 912, 1023, 1024, 1440, 1920]
)
@LANGUAGES
def test_drawing_and_text_at_every_width(open_home, language, width):
    page = open_home(language, width)
    assert page.evaluate("document.documentElement.scrollWidth") == width
    hero = page.locator("[data-hero]").bounding_box()
    drawing = page.locator("[data-hero-drawing]")
    expect(drawing).to_have_attribute("aria-hidden", "true")
    large, small = drawing.locator("[data-size=large]"), drawing.locator("[data-size=small]")
    is_large = width >= 640
    expect(large).to_be_visible(visible=is_large)
    expect(small).to_be_visible(visible=not is_large)
    if not is_large:
        assert hero["height"] == 850
    else:
        assert hero["height"] == pytest.approx(min(width * 870 / 1440, 870), abs=2)
    # At the bottom: on the left in Persian, and mirrored on the right in English.
    box = (large if is_large else small).bounding_box()
    assert bottom(box) == pytest.approx(bottom(hero), abs=1)
    if language == "fa":
        assert box["x"] == pytest.approx(0, abs=1)
    else:
        assert box["x"] + box["width"] == pytest.approx(width, abs=1)
    flip = drawing.evaluate("(element) => new DOMMatrix(getComputedStyle(element).transform).a")
    assert flip == (-1 if language == "en" else 1)
    # The text starts at the edge of the page, and does not touch the tree of the drawing.
    scale = box["width"] / (1440 if is_large else 760)
    side = min(width, 1440) if is_large else width
    for part in page.locator("h1, .hero-subtitle, .hero a").all():
        text = part.evaluate(
            """(element) => {
                const range = document.createRange();
                range.selectNodeContents(element);
                const {left, right, bottom} = range.getBoundingClientRect();
                return {left, right, bottom: bottom + scrollY};
            }"""
        )
        if is_large:
            tree = 697 * scale + 8
            assert text["left"] > tree if language == "fa" else text["right"] < width - tree
        else:
            assert text["bottom"] < bottom(hero) - 700 * scale
    assert get_distance_to_arc(page) > 10
    title = page.locator("h1").bounding_box()
    edge = (width - side) / 2 + (74 if width >= 1280 else 40 if width >= 1024 else 20)
    start = width - title["x"] - title["width"] if language == "fa" else title["x"]
    assert start == pytest.approx(edge, abs=1)


@pytest.mark.parametrize("width", [1024, 1440, 1500, 1920])
@LANGUAGES
def test_no_piece_of_the_arc_is_left_in_the_corner(open_home, language, width):
    page = open_home(language, width)
    top = page.locator("[data-hero]").bounding_box()["y"]
    clip = {"x": width - 40 if language == "fa" else 0, "y": top, "width": 40, "height": 40}
    corner = Image.open(BytesIO(page.screenshot(clip=clip))).convert("RGB")
    assert corner.getcolors() == [(1600, corner.getpixel((0, 0)))]
    # The end of the arc is there when the whole arc fits, so that it never stops in the middle.
    expect(page.locator(".hero-arc-end")).to_be_visible(visible=width == 1920)


def get_distance_to_arc(page):
    """Return the space between the short line under the subtitle and the long arc."""
    return page.evaluate(
        """() => {
            const visible = (element) => element.getClientRects().length > 0;
            const arc = [...document.querySelectorAll(".hero-arc")].find(visible);
            const matrix = arc.getScreenCTM();
            const center = new DOMPoint(980, 298).matrixTransform(matrix);
            const radius = 546 * Math.abs(matrix.a);
            const line = document.querySelector(".hero-line");
            const {left, right, top, bottom} = line.getBoundingClientRect();
            const distances = [];
            for (let x = left; x <= right; x += 1) {
                for (const y of [top, bottom]) {
                    distances.push(Math.abs(Math.hypot(x - center.x, y - center.y) - radius));
                }
            }
            return Math.min(...distances);
        }"""
    )


@pytest.mark.parametrize("width", [600, 640, 700, 768, 1023])
@LANGUAGES
def test_cards_and_newsletter_on_a_tablet(open_home, language, width):
    page = open_home(language, width)
    tops = {card.bounding_box()["y"] for card in page.locator("[data-lessons] article").all()}
    assert len(tops) == (1 if width >= 640 else 3)
    # Nothing comes out of its card.
    assert page.evaluate(
        """() => [...document.querySelectorAll("[data-lessons] article, [data-newsletter]")]
            .every((box) => box.scrollWidth <= box.clientWidth)"""
    )
    title = page.locator("[data-newsletter] h2").bounding_box()
    form = page.locator("[data-newsletter] form").bounding_box()
    is_one_row = form["y"] < bottom(title) and title["y"] < bottom(form)
    assert is_one_row == (width >= 700)


@LANGUAGES
def test_arc_does_not_go_through_the_button(open_home, language):
    page = open_home(language, 390)
    button = page.locator(".hero a")
    expect(button).to_have_css("color", TEXT)

    def alpha():
        return button.evaluate(
            """(element) => {
                const canvas = document.createElement("canvas").getContext("2d");
                canvas.fillStyle = getComputedStyle(element).backgroundColor;
                canvas.fillRect(0, 0, 1, 1);
                return canvas.getImageData(0, 0, 1, 1).data[3];
            }"""
        )

    assert alpha() == 255
    button.hover()
    assert alpha() == 255


@pytest.mark.parametrize("missing", ["nothing", "podcast", "lessons", "school", "resume", "author"])
def test_gaps_stay_the_same_when_a_part_is_missing(open_home, width, missing):
    changes = {
        "podcast": {"show_podcast_on_home": False},
        "school": {"show_school": False},
        "resume": {"show_resume": False},
    }.get(missing, {})
    if missing == "lessons":
        from school.models import Lesson

        Lesson.objects.all().delete()
    if missing == "author":
        Author.objects.update(name_fa="", role_fa="", field_and_degree_fa="")
    page = open_home("fa", width, **changes)
    names = ["introduction", "lessons", "podcast", "newsletter"]
    shown = [name for name in names if page.locator(f"[data-{name}]").count()]
    gone = {"school": ["lessons", "podcast"], "author": ["introduction"]}.get(missing, [missing])
    assert shown == [name for name in names if name not in gone]
    hero = page.locator("[data-hero]").bounding_box()
    boxes = [page.locator(f"[data-{name}]").bounding_box() for name in shown]
    footer = page.locator("body > footer").bounding_box()
    is_large = width >= 1024
    assert hero["height"] == (870 if is_large else 850)
    if "introduction" in shown:
        first, *boxes = boxes
        assert first["y"] == pytest.approx(bottom(hero), abs=1)
    else:
        first = hero
    assert boxes[0]["y"] - bottom(first) == pytest.approx(60 if is_large else 46, abs=1)
    for upper, lower in zip(boxes, boxes[1:], strict=False):
        assert lower["y"] - bottom(upper) == pytest.approx(64 if is_large else 48, abs=1)
    assert footer["y"] - bottom(boxes[-1]) == pytest.approx(44 if is_large else 40, abs=1)


@LANGUAGES
def test_episodes_play_on_the_homepage(open_home, width, language, assert_no_green):
    # An address without a file: only the look of the button is checked here.
    page = open_home(language, width)
    assert_no_green(page)
    rows = page.locator("[data-podcast] [data-player]")
    expect(rows).to_have_count(3)
    expect(page.locator("[data-podcast] [data-date]")).to_have_count(0)
    title = Episode.objects.get(number=3)
    name = title.title_fa if language == "fa" else title.title_en
    label = fa("Play %(title)s") % {"title": name} if language == "fa" else f"Play {name}"
    expect(rows.first.get_by_role("button", name=label, exact=True)).to_be_visible()
    # The search has no page yet.
    expect(page.locator("a[href*=search], [data-search]")).to_have_count(0)
