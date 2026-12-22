"""The approved look of the site. The pages show only demo data, on a fixed day."""

from datetime import UTC, datetime

import pytest
from django.core.management import call_command
from PIL import Image

from .snapshots import AREA_TOLERANCE, check_snapshot, compare

pytestmark = pytest.mark.e2e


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
