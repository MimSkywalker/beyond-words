import re
from io import StringIO

import pytest
from django.core.management import call_command

from contact import demo
from contact.models import ContactMessage, Service
from core.models import SiteSettings
from tests.utils import fa

from .factories import ContactMessageFactory
from .utils import restore_default_services

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def services(db):
    restore_default_services()


@pytest.fixture
def seed_demo(settings):
    settings.DEBUG = True

    def run(*args):
        output = StringIO()
        call_command("seed_demo", "--only=contact", *args, stdout=output)
        return output.getvalue()

    return run


def everything():
    return list(ContactMessage.objects.values())


def without_keys(rows):
    return [{name: value for name, value in row.items() if name != "id"} for row in rows]


def test_five_messages_read_and_unread_in_both_languages(seed_demo):
    seed_demo()
    messages = list(ContactMessage.objects.all())
    assert len(messages) == 5
    assert {message.is_read for message in messages} == {True, False}
    assert {message.language for message in messages} == {"fa", "en"}
    assert {bool(message.phone) for message in messages} == {True, False}
    assert [message.created_at for message in messages] == [
        sample["created_at"] for sample in demo.MESSAGES
    ]
    for message in messages:
        message.full_clean()
        # Each one belongs to a real service, or is about something else.
        assert (message.service.title_fa if message.service else fa("Other subject")) == (
            message.subject
        )


def test_addresses_and_numbers_are_fake():
    for sample in demo.MESSAGES:
        assert sample["email"].endswith("@example.com")
        assert set(re.sub(r"\D", "", sample["phone"]).removeprefix("98")) <= {"0"}
        assert not re.search(r"@|https?:|\d", sample["body"])


def test_running_again_makes_no_copies_and_keeps_the_read_state(seed_demo):
    seed_demo()
    ContactMessage.objects.update(is_read=True)
    before = everything()
    seed_demo()
    assert everything() == before


def test_reset_gives_the_same_messages_again(seed_demo):
    seed_demo()
    before = everything()
    # Opened, and with a service that was deleted.
    ContactMessage.objects.update(is_read=True)
    seed_demo("--reset")
    assert without_keys(everything()) == without_keys(before)


@pytest.mark.parametrize(
    "change",
    [
        {"name": "x"},
        {"email": "x@example.com"},
        {"phone": "000"},
        {"subject": "x"},
        {"body": "x"},
        {"language": "en"},
        {"ip_hash": "a" * 64},
    ],
)
def test_reset_keeps_a_message_that_differs_from_the_sample(seed_demo, change):
    seed_demo()
    message = ContactMessage.objects.first()
    ContactMessage.objects.filter(pk=message.pk).update(**change)
    demo.reset()
    assert ContactMessage.objects.get().pk == message.pk


def test_reset_keeps_real_messages_and_services(seed_demo):
    seed_demo()
    real = ContactMessageFactory(ip_hash="a" * 64)
    Service.objects.filter(icon="feather").delete()
    Service.objects.filter(icon="users").update(title_fa="عنوان تازه")
    services = list(Service.objects.values())
    demo.reset()
    assert list(ContactMessage.objects.all()) == [real]
    assert list(Service.objects.values()) == services
    seed_demo("--reset")
    assert ContactMessage.objects.count() == 6
    assert list(Service.objects.values()) == services


def test_messages_are_made_without_any_service(seed_demo):
    Service.objects.all().delete()
    seed_demo()
    assert ContactMessage.objects.filter(service=None).count() == 5
    demo.reset()
    assert not ContactMessage.objects.exists()


@pytest.mark.parametrize("args", [[], ["--reset"]])
def test_page_is_not_turned_on_and_the_note_says_so(seed_demo, args):
    note = (
        'contact: the page is hidden until you turn on "show the contact page" '
        "in the site settings\n"
    )
    assert seed_demo(*args) == note
    assert not SiteSettings.objects.exists()
    SiteSettings(email="real@example.org").save()
    assert seed_demo(*args) == note
    saved = SiteSettings.objects.get()
    assert (saved.show_contact, saved.message_email) == (False, "")

    SiteSettings(show_contact=True).save()
    assert seed_demo(*args) == "contact: done\n"
