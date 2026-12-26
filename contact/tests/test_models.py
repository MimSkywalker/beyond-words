from datetime import UTC, datetime, timedelta

import pytest
from django.core.exceptions import ValidationError
from django.db import connection
from django.utils import timezone, translation

from contact.models import ContactMessage, Service
from core.templatetags.icons import icon
from tests.utils import fa

from .factories import ContactMessageFactory, ServiceFactory

pytestmark = pytest.mark.django_db


@pytest.fixture(autouse=True)
def no_services(db):
    Service.objects.all().delete()


def errors_of(item, **options):
    with translation.override("fa"):
        try:
            item.full_clean(**options)
        except ValidationError as error:
            return error.message_dict
    return {}


# Services


def test_new_service_goes_to_the_end():
    first, second = ServiceFactory.create_batch(2)
    assert [first.order, second.order] == [0, 1]
    second.order, first.order = 0, 1
    first.save()
    second.save()
    assert list(Service.objects.all()) == [second, first]


@pytest.mark.parametrize("empty", ["", None, "  "])
def test_service_without_an_english_title_is_only_in_persian(empty):
    service = ServiceFactory(title_en=empty)
    assert list(Service.objects.visible_in("fa")) == [service]
    assert list(Service.objects.visible_in("en")) == []
    assert service.english_status == Service.EnglishStatus.HIDDEN


def test_missing_english_description_is_empty_and_never_persian():
    service = ServiceFactory(description_en="")
    assert list(Service.objects.visible_in("en")) == [service]
    assert service.english_status == Service.EnglishStatus.INCOMPLETE
    with translation.override("en"):
        assert service.title == "Sample Service"
        assert not service.description


def test_what_a_service_needs():
    names = ["order", "title", "description"]  # No form has the untranslated columns.
    empty = Service(title_fa="", title_en="", description_fa="", description_en="")
    assert set(errors_of(empty, exclude=names)) == {"title_fa", "icon"}
    assert set(errors_of(ServiceFactory.build(icon="rocket"), exclude=names)) == {"icon"}
    assert errors_of(ServiceFactory.build(description_fa="", title_en=""), exclude=names) == {}


@pytest.mark.parametrize("name", Service.Icon.values)
def test_every_icon_can_be_drawn_and_has_a_persian_label(name):
    assert "<svg" in icon(name)
    with translation.override("fa"):
        assert not Service.Icon(name).label.isascii()


# Messages


def test_message_needs_everything_but_the_phone():
    assert set(errors_of(ContactMessage())) == {"name", "email", "subject", "body", "language"}
    assert errors_of(ContactMessageFactory.build(phone="")) == {}


@pytest.mark.parametrize(
    ("name", "limit"), [("name", 100), ("phone", 30), ("subject", 200), ("body", 5000)]
)
def test_longest_text_of_a_message(name, limit):
    # Django checks the length of a long text only in the form.
    field = ContactMessage._meta.get_field(name).formfield()
    assert field.clean("ا" * limit)
    with pytest.raises(ValidationError):
        field.clean("ا" * (limit + 1))


def test_new_message_is_unread_and_has_the_time_of_now():
    message = ContactMessageFactory()
    assert message.is_read is False
    assert timezone.now() - message.created_at < timedelta(minutes=1)
    with translation.override("fa"):
        assert message.get_is_read_display() == fa("Unread")


def test_newest_message_is_first_and_a_fixed_date_is_kept():
    date = datetime(2026, 1, 1, tzinfo=UTC)
    old = ContactMessageFactory(created_at=date)
    new = ContactMessageFactory()
    assert list(ContactMessage.objects.all()) == [new, old]
    old.refresh_from_db()
    assert old.created_at == date


def test_deleting_a_service_keeps_its_messages_and_their_subject():
    service = ServiceFactory()
    message = ContactMessageFactory(service=service, subject=service.title_fa)
    service.delete()
    message.refresh_from_db()
    assert message.service is None
    assert message.subject == "خدمت نمونه"


def test_messages_have_an_index_for_the_limit_and_no_column_for_the_address():
    with connection.cursor() as cursor:
        table = ContactMessage._meta.db_table
        constraints = connection.introspection.get_constraints(cursor, table)
        columns = {
            column.name for column in connection.introspection.get_table_description(cursor, table)
        }
    assert constraints["contact_message_limit"]["columns"] == ["ip_hash", "created_at"]
    assert {name for name in columns if "ip" in name.split("_")} == {"ip_hash"}
