import re
from io import StringIO

import pytest
from django.core.management import call_command
from PIL import Image

from core import demo
from core.models import SiteSettings

pytestmark = pytest.mark.django_db


@pytest.fixture
def seed_demo(settings):
    settings.DEBUG = True

    def run(*args):
        output = StringIO()
        call_command("seed_demo", "--only=core", *args, stdout=output)
        return output.getvalue()

    return run


def assert_demo_values():
    saved = SiteSettings.objects.get()
    assert {name: getattr(saved, name) for name in demo.SETTINGS} == demo.SETTINGS
    assert Image.open(saved.photo).size == (800, 800)


def test_missing_row_is_filled(seed_demo):
    assert seed_demo() == "core: done\n"
    assert_demo_values()


def test_empty_row_made_by_the_site_is_filled(seed_demo):
    SiteSettings().save()
    assert seed_demo() == "core: done\n"
    assert_demo_values()


def test_empty_row_saved_in_the_admin_is_filled(seed_demo):
    # A form saves empty texts as "", not as NULL.
    texts = [name for name, value in demo.SETTINGS.items() if isinstance(value, str)]
    SiteSettings(**dict.fromkeys(texts, "")).save()
    assert seed_demo() == "core: done\n"
    assert_demo_values()


@pytest.mark.parametrize(
    "real", [{"phone": "real"}, {"intro_en": "real"}, {"show_journal": True}, {"photo": "real.jpg"}]
)
def test_filled_row_is_not_changed_at_all(seed_demo, real):
    SiteSettings(**real).save()
    before = SiteSettings.objects.values().get()
    assert "skipped" in seed_demo()
    assert SiteSettings.objects.values().get() == before


def test_running_again_changes_nothing_and_makes_no_copies(seed_demo, settings):
    seed_demo()
    before = SiteSettings.objects.values().get()
    seed_demo()
    seed_demo("--reset")
    assert SiteSettings.objects.values().get() == before
    files = [path.name for path in (settings.MEDIA_ROOT / "site").iterdir()]
    assert files == [demo.PHOTO_NAME]


def test_reset_restores_the_demo_values(seed_demo):
    SiteSettings(phone="real", site_name_fa="real").save()
    assert seed_demo("--reset") == "core: done\n"
    assert_demo_values()


def test_contact_details_are_fake():
    assert demo.SETTINGS["email"].endswith("@example.com")
    assert set(re.sub(r"\D", "", demo.SETTINGS["phone"]).removeprefix("98")) == {"0"}
    urls = [value for name, value in demo.SETTINGS.items() if name.endswith("_url")]
    assert all(url.startswith("https://example.com/") for url in urls)
