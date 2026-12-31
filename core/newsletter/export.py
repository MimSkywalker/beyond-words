"""The list of the subscribers as a file for Excel."""

import csv

from django.http import HttpResponse
from django.utils import timezone
from django.utils.translation import gettext as _

# Excel runs a cell that starts with one of these as a formula.
FORMULA_STARTS = ("=", "+", "-", "@", "\t", "\r", "\n")


def safe_cell(text):
    return f"'{text}" if text.startswith(FORMULA_STARTS) else text


def format_time(value):
    return timezone.localtime(value).strftime("%Y-%m-%d %H:%M") if value else ""


def export_subscribers(subscribers):
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = 'attachment; filename="newsletter-subscribers.csv"'
    response["Cache-Control"] = "no-store"
    # Without this mark, Excel shows Persian texts as strange signs.
    response.write("\ufeff")
    writer = csv.writer(response)
    writer.writerow(
        [
            _("email"),
            _("newsletter language"),
            _("status"),
            _("signed up at"),
            _("confirmed at"),
            _("unsubscribed at"),
        ]
    )
    for person in subscribers:
        writer.writerow(
            [
                safe_cell(person.email),
                person.get_language_display(),
                person.get_status_display(),
                format_time(person.created_at),
                format_time(person.confirmed_at),
                format_time(person.unsubscribed_at),
            ]
        )
    return response
