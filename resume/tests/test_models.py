import pytest
from django.core.exceptions import ValidationError
from django.utils import translation

from resume.models import Skill, Talk
from tests.utils import fa

from .factories import (
    FACTORIES,
    AwardFactory,
    CertificateFactory,
    EducationFactory,
    ExperienceFactory,
    SkillFactory,
    TalkFactory,
)

pytestmark = pytest.mark.django_db

REQUIRED = [(item, name) for item in FACTORIES for name in item._meta.model.required_texts]
OPTIONAL = [(item, name) for item in FACTORIES for name in item._meta.model.optional_texts]


def errors_of(item):
    """Return the errors of the form fields, as Fateme sees them."""
    with translation.override("fa"):
        try:
            # No form has the untranslated columns or the order.
            item.full_clean(exclude=["order", *item.required_texts, *item.optional_texts])
        except ValidationError as error:
            return error.message_dict
    return {}


# Order


@pytest.mark.parametrize("factory", FACTORIES)
def test_new_item_goes_to_the_end_and_the_order_is_kept(factory):
    first, second, third = factory.create_batch(3)
    assert [first.order, second.order, third.order] == [0, 1, 2]
    third.order = 0
    third.save()
    first.order = 5
    first.save()
    assert list(factory._meta.model.objects.all()) == [third, second, first]
    assert factory().order == 6


# English


def test_required_and_optional_texts_are_the_agreed_ones():
    texts = {
        item._meta.model.__name__: (
            item._meta.model.required_texts,
            item._meta.model.optional_texts,
        )
        for item in FACTORIES
    }
    assert texts == {
        "Education": (("degree", "field_of_study", "university"), ("faculty", "thesis_title")),
        "Certificate": (("name", "institution"), ()),
        "Experience": (("title", "place"), ("description",)),
        "Skill": (("name",), ()),
        "Award": (("title", "awarding_body"), ()),
        "Talk": (("title", "event"), ("location",)),
    }


@pytest.mark.parametrize("factory", FACTORIES)
def test_translated_item_is_shown_in_both_languages(factory):
    item = factory()
    objects = type(item).objects
    assert list(objects.visible_in("fa")) == list(objects.visible_in("en")) == [item]
    assert item.english_status == "shown"


@pytest.mark.parametrize("empty", [None, "", "  "])
@pytest.mark.parametrize(("factory", "name"), REQUIRED)
def test_item_without_a_required_english_text_is_only_in_persian(factory, name, empty):
    item = factory(**{f"{name}_en": empty})
    objects = type(item).objects
    assert list(objects.visible_in("fa")) == [item]
    assert list(objects.visible_in("en")) == []
    assert item.english_status == "hidden"
    # English is never needed to save an item.
    assert errors_of(item) == {}


@pytest.mark.parametrize(("factory", "name"), REQUIRED)
def test_persian_is_needed_to_save_an_item(factory, name):
    assert list(errors_of(factory.build(**{f"{name}_fa": ""}))) == [f"{name}_fa"]


@pytest.mark.parametrize("empty", [None, ""])
@pytest.mark.parametrize(("factory", "name"), OPTIONAL)
def test_missing_optional_english_is_incomplete_and_never_persian(factory, name, empty):
    item = factory(**{f"{name}_en": empty})
    assert item.english_status == "incomplete"
    assert list(type(item).objects.visible_in("en")) == [item]
    with translation.override("en"):
        assert not getattr(item, name)

    # Without a Persian text there is nothing to translate.
    setattr(item, f"{name}_fa", empty)
    assert item.english_status == "shown"


# Years


@pytest.mark.parametrize("factory", [CertificateFactory, AwardFactory, TalkFactory])
@pytest.mark.parametrize(
    ("jalali", "gregorian", "is_right"),
    [(1404, 2024, False), (1404, 2025, True), (1404, 2026, True), (1404, 2027, False)]
    + [(2025, 1404, False)],
)
def test_the_two_years_must_match(factory, jalali, gregorian, is_right):
    errors = errors_of(factory.build(year_jalali=jalali, year_gregorian=gregorian))
    assert ("year_gregorian" not in errors) is is_right


@pytest.mark.parametrize("name", ["year_jalali", "year_gregorian"])
def test_both_years_are_required(name):
    # Also for an item without English.
    assert list(errors_of(AwardFactory.build(title_en="", **{name: None}))) == [name]


def test_impossible_years_are_an_error_and_not_a_crash():
    for jalali in [4, 1299, 1501, 9999, 32000]:
        talk = TalkFactory.build(
            year_jalali=jalali, year_gregorian=jalali + 621, month_jalali=8, month_gregorian=11
        )
        assert list(errors_of(talk)) == ["year_jalali"]


PERIODS = pytest.mark.parametrize("factory", [EducationFactory, ExperienceFactory])


@PERIODS
@pytest.mark.parametrize("part", ["start", "end"])
def test_years_of_a_period_must_match(factory, part):
    errors = errors_of(factory.build(**{f"{part}_year_gregorian": 2030}))
    assert list(errors) == [f"{part}_year_gregorian"]


@PERIODS
@pytest.mark.parametrize("calendar", ["jalali", "gregorian"])
def test_end_is_filled_in_both_calendars_or_in_none(factory, calendar):
    name = f"end_year_{calendar}"
    assert errors_of(factory.build(**{name: None})) == {
        name: [fa("Fill in the end year in both calendars, or in none.")]
    }
    assert errors_of(factory.build(ongoing=True)) == {}


@PERIODS
def test_end_cannot_be_before_the_start(factory):
    def errors(start, end):
        return errors_of(
            factory.build(
                start_year_jalali=start[0],
                start_year_gregorian=start[1],
                end_year_jalali=end[0],
                end_year_gregorian=end[1],
            )
        )

    assert errors((1404, 2025), (1404, 2025)) == {}
    assert errors((1404, 2025), (1404, 2026)) == {}
    message = [fa("The end cannot be before the start.")]
    both = {"end_year_jalali": message, "end_year_gregorian": message}
    assert errors((1404, 2025), (1403, 2024)) == both
    # Wrong in one of the two calendars only.
    assert errors((1404, 2026), (1404, 2025)) == {"end_year_gregorian": message}
    assert errors((1404, 2025), (1403, 2025)) == {"end_year_jalali": message}


@PERIODS
def test_period_as_text(factory):
    ended, ongoing = factory.build(), factory.build(ongoing=True)
    with translation.override("fa"):
        assert (ended.date_text, ongoing.date_text) == ("۱۴۰۰ تا ۱۴۰۴", "۱۴۰۰ تا اکنون")
    with translation.override("en"):
        assert (ended.date_text, ongoing.date_text) == ("2021 – 2025", "2021 – present")


def test_heading_of_an_education_item():
    item = EducationFactory.build()
    with translation.override("fa"):
        assert str(item) == item.heading == "کارشناسی زبان‌شناسی"
    with translation.override("en"):
        assert item.heading == "B.A. in Linguistics"


# Months of a talk


def talk(jalali, gregorian):
    return TalkFactory.build(
        year_jalali=jalali[0],
        month_jalali=jalali[1],
        year_gregorian=gregorian[0],
        month_gregorian=gregorian[1],
    )


@pytest.mark.parametrize(
    ("jalali", "gregorian"),
    [
        ((1405, 8), (2026, 10)),
        ((1405, 8), (2026, 11)),
        # Dey is in two Gregorian years.
        ((1405, 10), (2026, 12)),
        ((1405, 10), (2027, 1)),
        ((1404, 12), (2026, 2)),
        ((1404, 12), (2026, 3)),
        # The last month of a leap year has one more day.
        ((1403, 12), (2025, 3)),
        ((1405, 1), (2026, 3)),
        ((1405, 1), (2026, 4)),
    ],
)
def test_months_with_a_common_day_match(jalali, gregorian):
    assert errors_of(talk(jalali, gregorian)) == {}


@pytest.mark.parametrize(
    ("jalali", "gregorian"),
    [
        ((1405, 8), (2026, 9)),
        ((1405, 8), (2026, 12)),
        # The right months of Dey, but each with the year of the other one.
        ((1405, 10), (2027, 12)),
        ((1405, 10), (2026, 1)),
        ((1405, 11), (2026, 1)),
        ((1405, 8), (2027, 11)),
    ],
)
def test_months_without_a_common_day_do_not_match(jalali, gregorian):
    message = fa("The two months do not match. Check the month and the year in both calendars.")
    assert errors_of(talk(jalali, gregorian)) == {"month_gregorian": [message]}


@pytest.mark.parametrize("calendar", ["jalali", "gregorian"])
def test_month_is_filled_in_both_calendars_or_in_none(calendar):
    item = talk((1405, 8), (2026, 11))
    setattr(item, f"month_{calendar}", None)
    message = fa("Choose the month in both calendars, or in none.")
    assert errors_of(item) == {f"month_{calendar}": [message]}


def test_date_of_a_talk_with_and_without_a_month():
    with_month, without = talk((1405, 8), (2026, 11)), talk((1405, None), (2026, None))
    assert errors_of(without) == {}
    with translation.override("fa"):
        assert (with_month.date_text, without.date_text) == ("آبان ۱۴۰۵", "۱۴۰۵")
    with translation.override("en"):
        assert (with_month.date_text, without.date_text) == ("Nov 2026", "2026")


def test_month_names_are_persian_for_both_calendars():
    with translation.override("fa"):
        months = {
            name: [str(label) for _value, label in Talk._meta.get_field(name).choices]
            for name in ["month_jalali", "month_gregorian"]
        }
    assert months["month_jalali"][::9] == ["فروردین", "دی"]
    assert months["month_gregorian"][::11] == ["ژانویه", "دسامبر"]
    assert {len(names) for names in months.values()} == {12}


# Levels


def test_levels_are_in_order_and_only_for_languages():
    assert Skill.Level.values == ["reading", "basic", "intermediate", "advanced", "native"]
    with translation.override("fa"):
        assert [str(label) for label in Skill.Level.labels] == [
            "توانایی خواندن متن",
            "مقدماتی",
            "متوسط",
            "پیشرفته",
            "زبان مادری",
        ]
    for level in ["", *Skill.Level.values]:
        assert errors_of(SkillFactory.build(language=True, level=level)) == {}
    assert errors_of(SkillFactory.build()) == {}
    assert errors_of(SkillFactory.build(level="basic")) == {
        "level": ["فقط زبان‌ها سطح دارند. برای مهارت، این را خالی بگذارید."]
    }
