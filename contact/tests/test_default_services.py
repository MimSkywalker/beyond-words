import re

import pytest
from django.apps import apps
from django.core.management import call_command

from contact.models import Service

from .utils import migration, restore_default_services

PERSIAN = re.compile(r"[\u0600-\u06FF]")

# The order of the design.
ICONS = [
    "users",
    "book-open",
    "clipboard-check",
    "file-search",
    "pen-line",
    "presentation",
    "handshake",
    "feather",
    "message-square-quote",
]


def migrate(*args):
    call_command("migrate", "contact", *args, verbosity=0)


def rows():
    return list(Service.objects.values())


@pytest.fixture
def before_the_services(transactional_db):
    """A database where the tables exist, but this migration has not run yet."""
    migrate("0001")
    Service.objects.all().delete()
    yield
    migrate()


def test_migration_adds_the_nine_services_to_an_empty_table(before_the_services):
    assert rows() == []
    migrate()
    assert [service.icon for service in Service.objects.all()] == ICONS
    assert [service.order for service in Service.objects.all()] == list(range(9))


def test_later_changes_are_never_undone(before_the_services):
    migrate()
    first, second, *others = Service.objects.all()
    first.title_fa, first.description_en, first.order = "عنوان تازه", "", 20
    first.save()
    second.delete()
    changed = rows()
    assert len(changed) == 8

    # The next deployment runs the command again.
    migrate()
    assert rows() == changed

    # Even going back and forward keeps them.
    migrate("0001")
    assert rows() == changed
    migrate()
    assert rows() == changed


def test_deleted_services_do_not_come_back(before_the_services):
    migrate()
    Service.objects.all().delete()
    migrate()
    assert rows() == []


def test_services_made_before_the_migration_are_left_alone(before_the_services):
    Service.objects.create(title_fa="خدمت دیگر", icon="globe")
    before = rows()
    migrate()
    assert rows() == before


@pytest.mark.django_db
def test_every_text_is_in_its_own_language_and_column():
    restore_default_services()
    for service in Service.objects.all():
        service.full_clean()
        assert service.english_status == Service.EnglishStatus.SHOWN
        assert PERSIAN.search(service.title_fa) and PERSIAN.search(service.description_fa)
        assert not PERSIAN.search(service.title_en + service.description_en)
    # The columns without a language must be the same as the Persian ones, as after a normal save.
    for row in Service.objects.rewrite(False).values():
        assert row["title"] == row["title_fa"]
        assert row["description"] == row["description_fa"]


@pytest.mark.django_db
def test_helper_always_gives_the_same_services():
    restore_default_services()
    first = Service.objects.first()
    first.title_fa = "عنوان تازه"
    first.save()
    restore_default_services()
    assert Service.objects.count() == 9
    assert Service.objects.first().title_fa == migration.SERVICES[0][1]


@pytest.mark.django_db
def test_running_the_function_twice_adds_nothing():
    restore_default_services()
    before = rows()
    migration.create_services(apps, None)
    assert rows() == before


def test_descriptions_have_no_numbers():
    texts = [text for service in migration.SERVICES for text in service[1:]]
    assert not any(char.isdigit() for text in texts for char in text)
