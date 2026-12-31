from django import template

from core import formatting

register = template.Library()


def skip_empty(function):
    """Show nothing for a missing value, such as a draft without a date."""

    def wrapper(value):
        return "" if value in (None, "") else function(value)

    return wrapper


register.filter("site_date", skip_empty(formatting.format_date))
register.filter("site_datetime", skip_empty(formatting.format_datetime))
register.filter("site_year", skip_empty(formatting.format_year))
register.filter("site_digits", skip_empty(formatting.format_digits))
register.filter("reading_time", skip_empty(formatting.format_reading_time))
register.filter("duration_minutes", skip_empty(formatting.format_minutes))
register.filter("duration_clock", skip_empty(formatting.format_clock))
register.filter("site_number", skip_empty(formatting.format_number))
register.filter("file_size", skip_empty(formatting.format_file_size))
