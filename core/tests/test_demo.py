import re
from io import StringIO

import pytest
from django.core.management import call_command
from PIL import Image

from core import demo
from core.models import Author, Delivery, MediaImage, Newsletter, SiteSettings, Subscriber
from core.newsletter.items import find_problems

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


def test_receiving_address_is_never_added_to_settings_that_are_filled_in(seed_demo):
    SiteSettings(email="real@example.org", show_contact=True).save()
    seed_demo()
    assert SiteSettings.objects.get().message_email == ""
    # The same after a person emptied the address of the demo.
    seed_demo("--reset")
    assert SiteSettings.objects.get().message_email == "messages@example.com"
    SiteSettings.objects.update(message_email="")
    seed_demo()
    assert SiteSettings.objects.get().message_email == ""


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


def test_images_are_made_once(seed_demo, settings):
    seed_demo()
    images = MediaImage.objects.order_by("pk")
    assert [image.name for image in images] == list(demo.IMAGES)
    assert all((image.width, image.height) == (800, 500) for image in images)
    assert any(not image.name.isascii() for image in images)
    # One of them has no English texts, and shows none in English.
    assert [bool(image.caption_en) for image in images] == [True, True, False]
    assert all(image.caption_fa and image.alt_fa for image in images)

    before = list(images.values())
    seed_demo()
    assert list(images.values()) == before
    seed_demo("--reset")
    assert images.count() == 3
    assert len(list((settings.MEDIA_ROOT / "library").iterdir())) == 3


def test_real_and_changed_images_are_kept(seed_demo):
    seed_demo()
    demo_image = MediaImage.objects.get(name="demo-vowels.png")
    demo_image.caption_fa = "changed"
    demo_image.save()
    MediaImage(name="real.png", image="library/real.png", width=1, height=1).save()
    seed_demo()
    demo_image.refresh_from_db()
    assert demo_image.caption_fa == "changed"
    seed_demo("--reset")
    assert MediaImage.objects.filter(name="real.png").exists()
    assert MediaImage.objects.get(name="demo-vowels.png").caption_fa != "changed"


def test_contact_details_are_fake():
    assert demo.SETTINGS["email"].endswith("@example.com")
    assert demo.SETTINGS["message_email"].endswith("@example.com")
    assert set(re.sub(r"\D", "", demo.SETTINGS["phone"]).removeprefix("98")) == {"0"}
    urls = [value for name, value in demo.SETTINGS.items() if name.endswith("_url")]
    assert all(url.startswith("https://example.com/") for url in urls)


def test_author_profile_is_filled_only_while_it_is_empty(seed_demo):
    seed_demo()
    author = Author.objects.get()
    assert {name: getattr(author, name) for name in demo.AUTHOR} == demo.AUTHOR
    Author.objects.update(role_fa="real")
    seed_demo("--reset")
    assert Author.objects.get().role_fa == "real"


def test_newsletters_and_twenty_invented_subscribers(seed_demo):
    for args in [[], [], ["--reset"]]:
        seed_demo(*args)
        assert Subscriber.objects.count() == 20
        assert set(Subscriber.objects.values_list("status", flat=True)) == set(Subscriber.Status)
        # Nothing waits, so the command that sends has nothing to do.
        statuses = Newsletter.objects.order_by("status").values_list("status", flat=True)
        assert list(statuses) == ["draft", "sent"]
        assert set(Delivery.objects.values_list("status", flat=True)) == {"sent"}
    addresses = Subscriber.objects.values_list("email", flat=True)
    assert all(address.endswith("@example.com") for address in addresses)


def test_real_subscribers_and_changed_newsletters_are_kept(seed_demo):
    seed_demo()
    Subscriber.objects.create(email="real@example.org", language="fa")
    Newsletter.objects.filter(status="draft").update(subject="changed")
    seed_demo("--reset")
    assert Subscriber.objects.count() == 21
    assert Newsletter.objects.filter(subject="changed").exists()


def test_demo_newsletters_get_their_lessons_from_the_school(settings):
    settings.DEBUG = True
    call_command("seed_demo", stdout=StringIO())
    for newsletter, lessons in zip(Newsletter.objects.order_by("status"), [2, 1], strict=True):
        assert newsletter.lessons.count() == lessons
        assert newsletter.episodes.count() == 1
        assert find_problems(newsletter) == []
