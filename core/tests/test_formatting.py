from datetime import UTC, date, datetime, timedelta

import pytest
from django.template import Context, Template
from django.utils import translation

from core.formatting import format_datetime, format_month, get_direction

DAY = date(2026, 12, 9)


def render(filter_name, value, language):
    template = Template("{% load formatting %}{{ value|" + filter_name + " }}")
    with translation.override(language):
        return template.render(Context({"value": value}))


@pytest.mark.parametrize(
    ("filter_name", "value", "persian", "english"),
    [
        ("site_date", DAY, "۱۸ آذر ۱۴۰۵", "December 9, 2026"),
        ("site_date", date(2026, 3, 21), "۱ فروردین ۱۴۰۵", "March 21, 2026"),
        # 1403 was a leap year, so its last month had 30 days.
        ("site_date", date(2025, 3, 20), "۳۰ اسفند ۱۴۰۳", "March 20, 2025"),
        ("site_year", DAY, "۱۴۰۵", "2026"),
        # The Persian year is still the old one in winter.
        ("site_year", date(2027, 1, 5), "۱۴۰۵", "2027"),
        ("site_digits", 1234567890, "۱۲۳۴۵۶۷۸۹۰", "1234567890"),
        ("site_digits", "2nd", "۲nd", "2nd"),
        ("site_digits", 0, "۰", "0"),
        ("reading_time", 8, "۸ دقیقه", "8 min read"),
        ("duration_minutes", timedelta(minutes=24, seconds=10), "۲۴ دقیقه", "24 min"),
        ("duration_minutes", timedelta(seconds=20), "۱ دقیقه", "1 min"),
        ("duration_clock", timedelta(minutes=24, seconds=10), "۲۴:۱۰", "24:10"),
        ("duration_clock", timedelta(seconds=9), "۰۰:۰۹", "00:09"),
        ("duration_clock", timedelta(hours=1, minutes=5, seconds=9), "۱:۰۵:۰۹", "1:05:09"),
    ],
)
def test_filter_in_both_languages(filter_name, value, persian, english):
    assert render(filter_name, value, "fa") == persian
    assert render(filter_name, value, "en") == english


def test_datetime_uses_the_day_in_tehran():
    # 21:00 in UTC is already half past midnight of the next day in Tehran.
    moment = datetime(2026, 12, 8, 21, 0, tzinfo=UTC)
    assert render("site_date", moment, "en") == "December 9, 2026"
    assert render("site_date", moment, "fa") == "۱۸ آذر ۱۴۰۵"
    assert render("site_date", datetime(2026, 12, 9, 8, 0), "en") == "December 9, 2026"


@pytest.mark.parametrize("filter_name", ["site_date", "site_year", "site_digits", "reading_time"])
@pytest.mark.parametrize("value", [None, ""])
def test_missing_value_shows_nothing(filter_name, value):
    assert render(filter_name, value, "fa") == ""


def test_month_names_are_translated():
    months = [render("site_date", date(2026, month, 25), "fa").split()[1] for month in range(1, 13)]
    assert len(set(months)) == 12
    assert not any(name.isascii() for name in months)


@pytest.mark.parametrize(
    ("language", "values", "text"),
    [
        ("fa", (1405, 8), "آبان ۱۴۰۵"),
        ("fa", (1405, None), "۱۴۰۵"),
        ("fa", (1405,), "۱۴۰۵"),
        ("en", (2026, 11), "Nov 2026"),
        ("en", (2026, None), "2026"),
    ],
)
def test_month_and_year_without_converting(language, values, text):
    with translation.override(language):
        assert format_month(*values) == text


def test_date_with_the_time_in_tehran():
    value = datetime(2026, 1, 1, 21, 5, tzinfo=UTC)
    with translation.override("fa"):
        assert format_datetime(value) == "۱۲ دی ۱۴۰۴، ۰۰:۳۵"
    with translation.override("en"):
        assert format_datetime(value) == "January 2, 2026, 00:35"


@pytest.mark.parametrize(
    ("text", "direction"),
    [
        ("سلام، یک پرسش دارم.", "rtl"),
        # The first word does not decide, and neither does a long link.
        ("IPA چیست؟", "rtl"),
        ("نشانی: https://example.com/a-very-long-address/of-one-page/ این است", "rtl"),
        ("Hello, I have a question.", "ltr"),
        ("What does the word واج mean?", "ltr"),
        ("Sample Sender", "ltr"),
        # Without letters, the text is as the Persian text around it.
        ("123 ...", "rtl"),
        ("", "rtl"),
    ],
)
def test_direction_follows_most_of_the_words(text, direction):
    assert get_direction(text) == direction
