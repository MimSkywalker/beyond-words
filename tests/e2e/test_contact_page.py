"""The look of the contact page, also with content that the designs do not show."""

from io import BytesIO

import pytest
from django.urls import reverse
from django.utils.translation import gettext, override
from PIL import Image
from playwright.sync_api import expect

from contact.models import ContactMessage, Service
from contact.tests.factories import ContactMessageFactory, ServiceFactory
from contact.tests.utils import restore_default_services
from core.models import SiteSettings

pytestmark = pytest.mark.e2e

EMAIL = "fateme@example.com"
PHONE = "+98 000 000 0000"
WIDTHS = [320, 360, 390, 768, 1023, 1024, 1280, 1440]
TEXT = "rgb(68, 68, 65)"
ORANGE = "rgb(240, 128, 60)"
CARDS = "[data-section=services] li"


@pytest.fixture(params=["fa", "en"])
def language(request):
    with override(request.param):
        yield request.param


@pytest.fixture(autouse=True)
def contact_page(db):
    SiteSettings(show_contact=True, email=EMAIL, phone=PHONE).save()
    restore_default_services()


@pytest.fixture
def show(watched_page, live_server):
    def run(width=None):
        if width:
            watched_page.set_viewport_size({"width": width, "height": 900})
        watched_page.goto(live_server.url + reverse("contact:index"), wait_until="networkidle")
        return watched_page

    return run


def get_boxes(locator):
    return [item.bounding_box() for item in locator.all()]


def assert_fits(page):
    """Nothing makes the page scroll sideways, and no text comes out of its card."""
    assert page.evaluate("document.documentElement.scrollWidth") <= page.viewport_size["width"]
    outside = page.evaluate(
        """() => [...document.querySelectorAll("main .card, main [data-section=details]")]
            .filter((box) => box.scrollWidth > box.clientWidth).map((box) => box.innerText)"""
    )
    assert outside == []


# How easy it is to read a color on the white field, as in WCAG.
CONTRAST = """([selector, pseudo]) => {
    const canvas = document.createElement("canvas").getContext("2d", {willReadFrequently: true});
    canvas.fillStyle = getComputedStyle(document.querySelector(selector), pseudo).color;
    canvas.fillRect(0, 0, 1, 1);
    const [red, green, blue] = [...canvas.getImageData(0, 0, 1, 1).data]
        .map((value) => value / 255)
        .map((value) => (value <= 0.04045 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4));
    return 1.05 / (0.2126 * red + 0.7152 * green + 0.0722 * blue + 0.05);
}"""


def test_page_fits_every_width(show, language, assert_no_green):
    page = show()
    for width in WIDTHS:
        page.set_viewport_size({"width": width, "height": 900})
        assert_fits(page)
        # A normal address stays on one line, also beside the form.
        if width >= 390:
            assert page.locator("dd a").first.bounding_box()["height"] < 30, width
    assert_no_green(page)


# The empty space between the text of the title and the nearest part of the drawing beside it.
TITLE_SPACE = """() => {
    const range = document.createRange();
    range.selectNodeContents(document.querySelector("h1"));
    const title = range.getBoundingClientRect();
    const shapes = [...document.querySelectorAll("[data-bubbles] :is(circle, path)")]
        .map((shape) => shape.getBoundingClientRect()).filter((box) => box.width);
    return document.dir === "rtl"
        ? title.left - Math.max(...shapes.map((box) => box.right))
        : Math.min(...shapes.map((box) => box.left)) - title.right;
}"""


@pytest.mark.parametrize("screen", [390, 360, 320])
def test_title_keeps_its_space_from_the_drawing(show, language, screen):
    page = show(screen)
    # Two more pixels for the line around the circle.
    assert page.evaluate(TITLE_SPACE) >= 16 + 2
    # The title stays on one line, with its orange line under it.
    assert page.locator("h1").bounding_box()["height"] < 80
    assert_fits(page)


@pytest.mark.parametrize(("width", "columns"), [(390, 1), (768, 2), (1024, 3), (1440, 3)])
@pytest.mark.parametrize("number", [1, 2, 9, 10])
def test_cards_fill_the_rows_from_the_start(show, language, width, columns, number):
    for service in Service.objects.all()[number:]:
        service.delete()
    if number > 9:
        ServiceFactory(order=99)
    page = show(width)
    boxes = get_boxes(page.locator(CARDS))
    assert len(boxes) == number
    title = page.locator("[data-section=services] h2").bounding_box()
    for index, box in enumerate(boxes):
        first = boxes[index - index % columns]
        assert (box["y"], box["height"]) == (first["y"], first["height"])
        assert box["width"] == pytest.approx(boxes[0]["width"], abs=0.1)
    # The first card of the last row stands under the title, at the start of the line.
    last = boxes[(number - 1) // columns * columns]
    if language == "fa":
        assert last["x"] + last["width"] == pytest.approx(title["x"] + title["width"], abs=0.1)
    else:
        assert last["x"] == pytest.approx(title["x"], abs=0.1)


@pytest.mark.parametrize("has_services", [True, False])
def test_line_above_the_form_only_follows_services(show, has_services):
    if not has_services:
        Service.objects.all().delete()
    page = show(1440)
    expect(page.locator("[data-section=services]")).to_have_count(int(has_services))
    expect(page.locator("#message")).to_have_css(
        "border-top-width", "1px" if has_services else "0px"
    )


@pytest.mark.parametrize("screen", [390, 768, 1024, 1440])
def test_form_keeps_its_width_without_contact_details(show, language, screen):
    widths = []
    for email, phone in [(EMAIL, PHONE), (EMAIL, ""), ("", PHONE), ("", "")]:
        SiteSettings(show_contact=True, email=email, phone=phone).save()
        page = show(screen)
        expect(page.locator("[data-section=details] dt")).to_have_count(bool(email) + bool(phone))
        expect(page.locator("[data-section=details]")).to_have_count(int(bool(email or phone)))
        widths.append(page.locator("[data-form-card]").bounding_box()["width"])
    assert len(set(widths)) == 1


@pytest.mark.parametrize("screen", [320, 390, 768, 1024, 1440])
def test_very_long_texts_stay_inside(show, language, screen):
    service = Service.objects.first()
    service.title_fa, service.title_en = "واژه" * 50, "word" * 50
    service.description_fa = service.description_en = ""
    service.save()
    SiteSettings(
        show_contact=True,
        email="a.very.long.sample.address." + "part" * 9 + "@department-of-linguistics.example.com",
        phone=PHONE,
    ).save()
    page = show(screen)
    assert_fits(page)
    # The options are long too.
    page.get_by_role("combobox").select_option(index=1)
    assert_fits(page)
    expect(page.locator(CARDS).first.locator("p")).to_have_count(0)


def test_form_fields(show, language, width):
    page = show()
    for name in ["name", "email", "phone", "subject"]:
        assert page.locator(f"#id_{name}").bounding_box()["height"] == 56
    assert page.locator("#id_body").bounding_box()["height"] == (180 if width >= 1024 else 160)
    # An address is written from left to right, but starts on the side of its label.
    side = "right" if language == "fa" else "left"
    for name in ["email", "phone"]:
        field = page.locator(f"#id_{name}")
        expect(field).to_have_css("direction", "ltr")
        actual = field.evaluate("field => getComputedStyle(field).textAlign")
        assert {"start": "left", "end": "right"}.get(actual, actual) == side
    expect(page.get_by_role("button", name=gettext("Send message"))).to_have_css("color", TEXT)


def test_pale_texts_of_the_form_are_easy_to_read(show):
    page = show(1440)
    subject = page.locator("#id_subject")
    for target in [["#id_email", "::placeholder"], ["#id_subject", None]]:
        assert 4.5 <= page.evaluate(CONTRAST, target) < 8, target
    subject.select_option("other")
    expect(subject).to_have_css("color", TEXT)


# The states of the form


def send(page, **values):
    """Fill in the form, press the button and wait for the answer."""
    for name, value in values.items():
        page.locator(f"#id_{name}").fill(value)
    if values:
        page.locator("#id_subject").select_option("other")
    page.get_by_role("button", name=gettext("Send message")).click()
    page.wait_for_load_state("networkidle")


VALID = {"name": "Sample Visitor", "email": "visitor@example.com", "body": "Text"}


def assert_notice(page):
    """The summary has the pale peach of the design, an orange line and an icon."""
    notice = page.locator(".notice")
    expect(notice).to_have_css("border-top-color", ORANGE)
    expect(notice.locator("svg")).to_be_visible()
    image = Image.open(BytesIO(notice.screenshot())).convert("RGB")
    assert image.getpixel((image.width // 2, 6)) == (0xFC, 0xF2, 0xEC)


def test_wrong_fields_have_an_orange_line_and_keep_their_place(
    show, language, width, assert_no_green
):
    page = show()
    fields = page.locator(".field :is(input, select, textarea)")
    before = get_boxes(fields)
    send(page)
    assert_notice(page)
    assert_fits(page)
    assert_no_green(page)
    for old, new in zip(before, get_boxes(fields), strict=True):
        assert [old[key] for key in ("x", "width", "height")] == [
            new[key] for key in ("x", "width", "height")
        ]
    for name in ["name", "email", "subject", "body"]:
        field = page.locator(f"#id_{name}")
        expect(field).to_have_css("border-top-color", ORANGE)
        expect(field).to_have_css("border-top-width", "1px")
        expect(field).to_have_css("box-shadow", f"{ORANGE} 0px 0px 0px 1px")
        error = page.locator(f"#id_{name}_error")
        expect(error).to_have_css("color", TEXT)
        expect(error.locator("xpath=preceding-sibling::*")).to_have_css("color", TEXT)
    # The phone number is not wrong.
    expect(page.locator("#id_phone")).to_have_css("box-shadow", "none")
    expect(page.locator(".field-error")).to_have_count(4)


def test_limit_uses_the_same_box_and_marks_no_field(show, language, width):
    page = show()
    send(page, **VALID)
    code = ContactMessage.objects.get().ip_hash
    ContactMessageFactory.create_batch(4, ip_hash=code)
    page = show()
    # The answer has the status 429, which is right here.
    page.route("**/contact/", lambda route: route.fulfill(response=route.fetch(), status=200))
    send(page, **VALID)
    assert_notice(page)
    assert_fits(page)
    expect(page.locator(".field-error, [aria-invalid]")).to_have_count(0)
    # The keyboard focus is shown around the whole box.
    expect(page.locator(".notice")).to_have_css("outline-style", "solid")
    expect(page.get_by_role("alert")).to_have_css("outline-style", "none")


def test_success_replaces_the_form_in_the_same_card(show, language, width, assert_no_green):
    page = show()
    card = page.locator("[data-form-card]").bounding_box()
    send(page, **VALID)
    expect(page.locator("form")).to_have_count(0)
    after = page.locator("[data-form-card]")
    assert after.bounding_box()["width"] == card["width"]
    expect(after.get_by_role("status")).to_be_visible()
    expect(page.locator("#message h2").first).to_have_text(gettext("Send a Message"))
    expect(page.locator("[data-section=details]")).to_be_visible()
    # Everything is in the middle of the card.
    middle = card["x"] + card["width"] / 2
    for part in [after.locator("svg"), after.get_by_role("link")]:
        part_box = part.bounding_box()
        assert part_box["x"] + part_box["width"] / 2 == pytest.approx(middle, abs=1)
    assert_fits(page)
    assert_no_green(page)
