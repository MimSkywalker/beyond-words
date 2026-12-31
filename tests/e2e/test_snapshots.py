"""The approved look of the site. The pages show only demo data, on a fixed day."""

from base64 import b64encode
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import unquote, urlsplit

import pytest
from django.conf import settings as site_settings
from django.core.management import call_command
from PIL import Image
from playwright.sync_api import expect

from contact.demo import MESSAGES
from contact.models import ContactMessage
from contact.notification import build_email
from contact.tests.utils import restore_default_services
from core.models import Newsletter, SiteSettings, Subscriber
from core.newsletter.emails import (
    build_already_subscribed,
    build_confirmation,
    build_newsletter,
)
from core.tests.factories import SubscriberFactory
from resume.models import ResumeProfile
from resume.tests.factories import pdf_file
from school.tests.factories import default_author
from tests.testapp.factories import ArticleFactory
from tests.testapp.urls import ArticleDetailView

from .snapshots import AREA_TOLERANCE, check_snapshot, compare

pytestmark = pytest.mark.e2e

SAMPLES = Path(__file__).parent / "samples"


@pytest.fixture(autouse=True)
def demo_site(db, settings, monkeypatch):
    # The year in the footer changes on another day in each calendar.
    now = datetime(2026, 12, 22, 9, tzinfo=UTC)
    monkeypatch.setattr("django.utils.timezone.now", lambda: now)
    settings.DEBUG = True
    call_command("seed_demo", "--only=core", verbosity=0)
    settings.DEBUG = False


def test_comparison_finds_a_small_change():
    image = Image.new("RGB", (100, 100), "#f8f7f4")
    changed = image.copy()
    assert compare(image, changed)[0] == 0
    changed.paste("#f0803c", (0, 0, 10, 2))
    assert compare(image, changed)[0] == 0.002 > AREA_TOLERANCE
    assert compare(image, image.resize((100, 101)))[0] == 1


@pytest.mark.parametrize("language", ["fa", "en"])
def test_header_and_footer(watched_page, live_server, width, language):
    page = watched_page
    page.goto(f"{live_server.url}/{language}/school/", wait_until="networkidle")
    check_snapshot(page.locator("body > header"), f"header-{language}-{width}")
    # A short page, with the footer at the bottom of the window. After a long one the footer can
    # start between two pixels, and that moves its lines.
    page.locator("main").evaluate(
        "main => (main.style = 'flex: 1 1 0; min-height: 0; overflow: hidden')"
    )
    check_snapshot(page.locator("body > footer"), f"footer-{language}-{width}")


@pytest.mark.parametrize("language", ["fa", "en"])
def test_open_menu(watched_page, live_server, language):
    page = watched_page
    page.set_viewport_size({"width": 390, "height": 844})
    page.goto(f"{live_server.url}/{language}/school/", wait_until="networkidle")
    page.locator("[data-menu-button]").click()
    check_snapshot(page, f"menu-{language}-390")


@pytest.mark.parametrize("language", ["fa", "en"])
def test_not_found_page(page, live_server, width, language):
    page.goto(f"{live_server.url}/{language}/unknown/", wait_until="networkidle")
    check_snapshot(page.locator("main"), f"404-{language}-{width}")


@pytest.mark.usefixtures("uploaded_files")
@pytest.mark.parametrize("language", ["fa", "en"])
def test_shared_components(watched_page, live_server, width, language):
    page = watched_page
    page.goto(f"{live_server.url}/{language}/dev/styleguide/", wait_until="networkidle")
    page.wait_for_function("document.documentElement.dataset.diagrams === 'ready'")
    components = page.locator("[data-components]")
    for image in components.locator("img").all():
        image.scroll_into_view_if_needed()
        expect(image).to_have_js_property("naturalWidth", 800)
    check_snapshot(components, f"components-{language}-{width}")


@pytest.fixture
def demo_resume(settings, monkeypatch, uploaded_files):
    """The demo items. The look does not depend on what is in the files, so none is printed."""
    pdfs = {"fa": pdf_file(), "en": pdf_file()}
    monkeypatch.setattr("resume.demo.make_pdfs", lambda get_context: pdfs)
    settings.DEBUG = True
    call_command("seed_demo", "--only=resume", verbosity=0)
    settings.DEBUG = False


def remove_photo():
    site = SiteSettings.objects.get()
    site.photo = ""
    site.save()


@pytest.mark.usefixtures("demo_resume")
@pytest.mark.parametrize("language", ["fa", "en"])
def test_resume(watched_page, live_server, width, language):
    page = watched_page
    page.goto(f"{live_server.url}/{language}/resume/", wait_until="networkidle")
    expect(page.locator("[data-portrait] img")).to_have_js_property("naturalWidth", 800)
    check_snapshot(page.locator("[data-band]"), f"resume-photo-{language}-{width}")
    remove_photo()
    page.reload(wait_until="networkidle")
    check_snapshot(page.locator("main"), f"resume-{language}-{width}")


@pytest.mark.usefixtures("demo_resume")
def test_resume_with_only_the_persian_file(watched_page, live_server, width):
    remove_photo()
    ResumeProfile.objects.update(pdf_en="")
    page = watched_page
    page.goto(f"{live_server.url}/en/resume/", wait_until="networkidle")
    check_snapshot(page.locator("[data-band]"), f"resume-persian-file-en-{width}")


@pytest.mark.usefixtures("demo_resume")
@pytest.mark.parametrize("language", ["fa", "en"])
def test_resume_on_paper(watched_page, live_server, language):
    page = watched_page
    # The width of A4 without its margins.
    page.set_viewport_size({"width": 673, "height": 1009})
    page.emulate_media(media="print")
    page.goto(f"{live_server.url}/{language}/resume/", wait_until="networkidle")
    check_snapshot(page.locator("main"), f"resume-print-{language}")


@pytest.fixture
def demo_school(settings, uploaded_files):
    default_author()
    settings.DEBUG = True
    call_command("seed_demo", "--only=core", verbosity=0)
    call_command("seed_demo", "--only=school", verbosity=0)
    settings.DEBUG = False


@pytest.mark.usefixtures("demo_school")
@pytest.mark.parametrize("language", ["fa", "en"])
@pytest.mark.parametrize(
    ("name", "path"),
    [("school", "school/"), ("lesson", "school/lessons/how-speech-sounds-are-made/")],
    ids=["school", "lesson"],
)
def test_school(watched_page, live_server, width, name, path, language):
    page = watched_page
    page.goto(f"{live_server.url}/{language}/{path}", wait_until="networkidle")
    if name == "lesson":
        expect(page.locator(".mermaid-diagram svg")).to_have_count(1)
        expect(page.locator(".katex-display")).to_have_count(1)
    for image in page.locator("main img").all():
        image.scroll_into_view_if_needed()
        expect(image).not_to_have_js_property("naturalWidth", 0)
    # The contents mark the section in view, so the page starts again at its top.
    page.evaluate("scrollTo(0, 0)")
    if name == "school":
        check_snapshot(page.locator("main"), f"school-{language}-{width}")
        return
    # In two parts, because one picture of the whole page is too large for the repository.
    check_snapshot(page.locator("[data-band]"), f"lesson-band-{language}-{width}")
    check_snapshot(page.locator("main > .site-container"), f"lesson-{language}-{width}")


@pytest.mark.usefixtures("demo_school")
@pytest.mark.parametrize("language", ["fa", "en"])
@pytest.mark.parametrize(
    ("name", "path"),
    [("podcast", ""), ("episode", "metaphor-in-everyday-speech/")],
    ids=["podcast", "episode"],
)
def test_podcast(watched_page, live_server, width, name, path, language):
    page = watched_page
    page.goto(f"{live_server.url}/{language}/school/podcast/{path}", wait_until="networkidle")
    for image in page.locator("main img").all():
        image.scroll_into_view_if_needed()
        expect(image).not_to_have_js_property("naturalWidth", 0)
    page.evaluate("scrollTo(0, 0)")
    check_snapshot(page.locator("main"), f"{name}-{language}-{width}")


def check_home(page, live_server, language, width):
    remove_photo()
    page.goto(f"{live_server.url}/{language}/", wait_until="networkidle")
    for image in page.locator("main img").all():
        image.scroll_into_view_if_needed()
        expect(image).not_to_have_js_property("naturalWidth", 0)
    page.evaluate("scrollTo(0, 0)")
    check_snapshot(page.locator("main"), f"home-{language}-{width}")


@pytest.mark.usefixtures("demo_school")
@pytest.mark.parametrize("language", ["fa", "en"])
def test_home(watched_page, live_server, width, language):
    check_home(watched_page, live_server, language, width)


@pytest.mark.usefixtures("demo_school")
@pytest.mark.parametrize("language", ["fa", "en"])
def test_home_on_a_tablet(watched_page, live_server, language):
    watched_page.set_viewport_size({"width": 768, "height": 1024})
    check_home(watched_page, live_server, language, 768)


@pytest.mark.parametrize("language", ["fa", "en"])
def test_newsletter_pages(watched_page, live_server, width, language):
    """Every page once, in the order of a real visitor."""
    page = watched_page
    address = f"{live_server.url}/{language}/newsletter/"

    def check(name):
        page.wait_for_load_state("networkidle")
        check_snapshot(page.locator("main"), f"newsletter-{name}-{language}-{width}")

    def press():
        page.locator("[data-newsletter-card] button").click()

    page.goto(address)
    page.locator("main input[type=email]").fill("reader@")
    press()
    expect(page.locator("main .field-error")).to_be_visible()
    check("form")
    page.locator("main input[type=email]").fill("reader@example.com")
    press()
    page.wait_for_url("**/check-email/")
    check("check-email")
    reader = Subscriber.objects.get(email="reader@example.com")
    page.goto(f"{address}confirm/{reader.confirm_token}/")
    check("confirm")
    press()
    expect(page.locator("[data-newsletter-card] button")).to_have_count(0)
    check("confirmed")
    page.goto(f"{address}unsubscribe/{reader.token}/")
    check("unsubscribe")
    press()
    expect(page.locator("[data-newsletter-card] button")).to_have_count(0)
    check("unsubscribed")


@pytest.mark.parametrize("language", ["fa", "en"])
def test_newsletter_with_an_invalid_link(page, live_server, width, language):
    page.goto(f"{live_server.url}/{language}/newsletter/confirm/wrong/", wait_until="networkidle")
    check_snapshot(page.locator("main"), f"newsletter-invalid-link-{language}-{width}")


# Without the live server, a connection to the test database stays open at the end.
@pytest.mark.usefixtures("live_server", "demo_school")
@pytest.mark.parametrize("email_width", [600, 390])
@pytest.mark.parametrize("language", ["fa", "en"])
def test_newsletter_emails(page, settings, email_width, language):
    # An address that is not real, so that it is the same in every run. The files come from disk.
    settings.SITE_URL = "https://site.example.com"
    folders = {"static": site_settings.BASE_DIR / "static", "media": Path(settings.MEDIA_ROOT)}

    def answer(route):
        folder, name = unquote(urlsplit(route.request.url).path).lstrip("/").split("/", 1)
        route.fulfill(path=folders[folder] / name)

    page.route(f"{settings.SITE_URL}/**", answer)
    reader = SubscriberFactory(language=language, token="t" * 43, confirm_token="c" * 43)  # noqa: S106
    emails = {
        "news": build_newsletter(Newsletter.objects.get(language=language), reader),
        "confirm": build_confirmation(reader),
        "already": build_already_subscribed(reader, language),
    }
    page.set_viewport_size({"width": email_width, "height": 500})
    for name, email in emails.items():
        page.set_content(email.alternatives[0][0], wait_until="load")
        for image in page.locator("img").all():
            expect(image).not_to_have_js_property("naturalWidth", 0)
        use_our_font_as_tahoma(page)
        check_snapshot(page.locator("body"), f"newsletter-email-{name}-{language}-{email_width}")


@pytest.mark.parametrize("language", ["fa", "en"])
def test_contact(watched_page, live_server, width, language):
    restore_default_services()
    page = watched_page
    page.goto(f"{live_server.url}/{language}/contact/", wait_until="networkidle")
    check_snapshot(page.locator("main"), f"contact-{language}-{width}")

    page.locator("#id_name").fill("Sample Visitor")
    page.locator("#id_email").fill("visitor@example")
    page.locator("main form button").click()
    expect(page.locator("main [role=alert]").first).to_be_visible()
    page.wait_for_load_state("networkidle")
    check_snapshot(page.locator("#message"), f"contact-error-{language}-{width}")

    page.locator("#id_email").fill("visitor@example.com")
    page.locator("#id_subject").select_option("other")
    page.locator("#id_body").fill("Sample message")
    page.locator("main form button").click()
    expect(page.locator("main [role=status]")).to_be_visible()
    page.wait_for_load_state("networkidle")
    check_snapshot(page.locator("#message"), f"contact-success-{language}-{width}")


@pytest.mark.parametrize("language", ["fa", "en"])
def test_contact_on_paper(watched_page, live_server, language):
    restore_default_services()
    page = watched_page
    # The width of A4 without its margins.
    page.set_viewport_size({"width": 673, "height": 1009})
    page.emulate_media(media="print")
    page.goto(f"{live_server.url}/{language}/contact/", wait_until="networkidle")
    check_snapshot(page.locator("main"), f"contact-print-{language}")


def use_our_font_as_tahoma(page):
    """Show an email in Shabnam, because not every computer has the font of the real email."""
    rules = []
    for weight, name in [(400, "Regular"), (700, "Bold")]:
        file = site_settings.BASE_DIR / f"static/fonts/shabnam/Shabnam-{name}.woff2"
        data = b64encode(file.read_bytes()).decode()
        rules.append(
            f"@font-face {{ font-family: Tahoma; font-weight: {weight};"
            f" src: url(data:font/woff2;base64,{data}); }}"
        )
    page.add_style_tag(content="".join(rules))
    loaded = page.evaluate(
        """async () => {
            await document.fonts.ready;
            return [...document.fonts].map((font) => font.status);
        }"""
    )
    assert loaded == ["loaded", "loaded"]


@pytest.mark.parametrize("email_width", [600, 390])
@pytest.mark.parametrize(("language", "number"), [("fa", 1), ("en", 2)], ids=["fa", "en"])
def test_contact_email(page, email_width, language, number):
    # The first message is Persian and has a phone number; the second is English and has none.
    message = ContactMessage(**MESSAGES[number - 1])
    assert message.language == language
    url = f"https://example.com/admin/contact/contactmessage/{number}/change/"
    email = build_email(message, "messages@example.com", url)
    page.set_viewport_size({"width": email_width, "height": 500})
    page.set_content(email.alternatives[0][0])
    use_our_font_as_tahoma(page)
    check_snapshot(page.locator("body"), f"contact-email-{language}-{email_width}")


@pytest.mark.urls("tests.testapp.root_urls")
@pytest.mark.usefixtures("uploaded_files")
@pytest.mark.parametrize(
    ("language", "label"), [("fa", "واج‌شناسی"), ("en", "Phonology")], ids=["fa", "en"]
)
def test_text(watched_page, live_server, monkeypatch, width, language, label):
    # The topics come with the lessons, in phase 4.
    monkeypatch.setattr(ArticleDetailView, "extra_context", {"label": label})
    ArticleFactory(title_fa="از واج تا تکواژ", title_en="From phoneme to morpheme", translated=True)
    ArticleFactory(
        slug="phoneme",
        show_in_english=True,
        title_fa="واج چیست و چرا مهم است؟",
        title_en="What is a phoneme, and why does it matter?",
        summary_fa=(
            "هر زبان از میان صداهای بی‌شمار گفتار، تنها تعدادی را برای جدا کردن معناها به کار "
            "می‌گیرد. این صداهای معناساز را واج می‌نامیم."
        ),
        summary_en=(
            "Out of the countless sounds of speech, each language uses only a few to keep "
            "meanings apart. We call these sounds phonemes."
        ),
        body_md_fa=(SAMPLES / "text.fa.md").read_text(encoding="utf-8"),
        body_md_en=(SAMPLES / "text.en.md").read_text(encoding="utf-8"),
    )
    page = watched_page
    page.goto(f"{live_server.url}/{language}/articles/phoneme/", wait_until="networkidle")
    page.wait_for_function("document.documentElement.dataset.diagrams === 'ready'")
    image = page.locator("figure img")
    image.scroll_into_view_if_needed()
    expect(image).to_have_js_property("naturalWidth", 800)
    # The file can be right while its place on the page is tiny.
    assert image.bounding_box()["width"] == page.locator("figure").bounding_box()["width"]
    expect(page.locator(".katex-display")).to_have_count(1)
    check_snapshot(page.locator("main > article"), f"text-{language}-{width}")
