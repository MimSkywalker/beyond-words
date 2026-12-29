"""Dates and numbers as visitors read them (Jalali and Persian digits, or Gregorian), and the
direction of a text that a visitor wrote.
"""

import unicodedata
from datetime import date, datetime

import jdatetime
from django.utils import timezone
from django.utils.formats import date_format
from django.utils.translation import get_language, gettext, pgettext_lazy

# The ten Persian digits, U+06F0 to U+06F9.
PERSIAN_DIGITS = str.maketrans(
    "0123456789", "\u06f0\u06f1\u06f2\u06f3\u06f4\u06f5\u06f6\u06f7\u06f8\u06f9"
)

JALALI_MONTHS = [
    pgettext_lazy("Jalali month", "Farvardin"),
    pgettext_lazy("Jalali month", "Ordibehesht"),
    pgettext_lazy("Jalali month", "Khordad"),
    pgettext_lazy("Jalali month", "Tir"),
    pgettext_lazy("Jalali month", "Mordad"),
    pgettext_lazy("Jalali month", "Shahrivar"),
    pgettext_lazy("Jalali month", "Mehr"),
    pgettext_lazy("Jalali month", "Aban"),
    pgettext_lazy("Jalali month", "Azar"),
    pgettext_lazy("Jalali month", "Dey"),
    pgettext_lazy("Jalali month", "Bahman"),
    pgettext_lazy("Jalali month", "Esfand"),
]


def to_local_date(value):
    """Return the calendar day in Tehran for a date or a datetime."""
    if isinstance(value, datetime):
        return timezone.localtime(value).date() if timezone.is_aware(value) else value.date()
    return value


def format_digits(value):
    text = str(value)
    return text.translate(PERSIAN_DIGITS) if get_language() == "fa" else text


def format_date(value):
    day = to_local_date(value)
    if get_language() != "fa":
        return date_format(day, "F j, Y")
    jalali = jdatetime.date.fromgregorian(date=day)
    return format_digits(f"{jalali.day} {JALALI_MONTHS[jalali.month - 1]} {jalali.year}")


def format_datetime(value):
    """Return the day and the clock time in Tehran."""
    time = format_digits(timezone.localtime(value).strftime("%H:%M"))
    return f"{format_date(value)}{gettext(', ')}{time}"


def format_year(value):
    day = to_local_date(value)
    if get_language() != "fa":
        return str(day.year)
    return format_digits(jdatetime.date.fromgregorian(date=day).year)


def format_month(year, month=None):
    """Write a month and its year in the current language, or only the year without a month.

    Both are already in the calendar of the language: nothing is converted here.
    """
    if month is None:
        return format_digits(year)
    if get_language() != "fa":
        return date_format(date(year, month, 1), "M Y")
    return format_digits(f"{JALALI_MONTHS[month - 1]} {year}")


def format_reading_time(minutes):
    return gettext("%(minutes)s min read") % {"minutes": format_digits(minutes)}


def format_minutes(duration):
    """Write the length of a recording in whole minutes."""
    minutes = max(1, round(duration.total_seconds() / 60))
    return gettext("%(minutes)s min") % {"minutes": format_digits(minutes)}


def format_clock(duration):
    """Write the length of a recording like a player: 24:10, or 1:05:09 from one hour on."""
    minutes, seconds = divmod(round(duration.total_seconds()), 60)
    hours, minutes = divmod(minutes, 60)
    text = f"{hours}:{minutes:02}:{seconds:02}" if hours else f"{minutes:02}:{seconds:02}"
    return format_digits(text)


def format_number(value):
    """Write a whole number with a separator for the thousands."""
    text = f"{value:,}"
    return format_digits(text.replace(",", "\u066c") if get_language() == "fa" else text)


def format_file_size(size):
    """Write a size in bytes as kilobytes, or as megabytes with one decimal."""
    if size < 1024 * 1024:
        return gettext("%(size)s KB") % {"size": format_digits(max(1, round(size / 1024)))}
    text = f"{size / 1024 / 1024:.1f}".removesuffix(".0")
    if get_language() == "fa":
        text = text.replace(".", "\u066b")
    return gettext("%(size)s MB") % {"size": format_digits(text)}


def get_direction(text):
    """Return "rtl" for a Persian text and "ltr" for a Latin one, for the attribute `dir`.

    `dir="auto"` looks only at the first letter, so a Persian text that starts with a Latin word
    gets the wrong direction, and many mail programs do not know it. Here every word counts once,
    so that one long link does not decide for a whole text.
    """
    words = {"rtl": 0, "ltr": 0}
    for word in text.split():
        sides = {unicodedata.bidirectional(letter) for letter in word}
        if sides & {"R", "AL"}:
            words["rtl"] += 1
        elif "L" in sides:
            words["ltr"] += 1
    return "ltr" if words["ltr"] > words["rtl"] else "rtl"
