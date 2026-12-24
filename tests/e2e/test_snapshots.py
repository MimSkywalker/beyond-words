"""The approved look of the site. The pages show only demo data, on a fixed day."""

from datetime import UTC, datetime
from pathlib import Path

import pytest
from django.core.management import call_command
from PIL import Image
from playwright.sync_api import expect

from core.models import SiteSettings
from resume.models import ResumeProfile
from resume.tests.factories import pdf_file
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
