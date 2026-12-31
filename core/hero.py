"""The main sentence of the homepage, with one part that is written in orange: ==word==."""

from django.core.exceptions import ValidationError
from django.utils.html import format_html
from django.utils.translation import gettext as _

MARK = "=="


def split_marked(text):
    """Return the text before the marked part, the part, and the text after it, or None."""
    parts = text.split(MARK)
    return parts if len(parts) == 3 and parts[1].strip() else None


def validate_marked_word(text):
    if MARK in text and split_marked(text) is None:
        raise ValidationError(
            _("Put == once before and once after the orange word, such as ==word==."),
            code="marks",
        )


def render_marked(text):
    """Return safe HTML with the marked part in <em>. Marks in a wrong place are left out."""
    if parts := split_marked(text):
        before, marked, after = parts
        # The orange word stays on one line with the next word, as in the designs.
        if after.startswith(" "):
            after = f"\u00a0{after.lstrip(' ')}"
        return format_html("{}<em>{}</em>{}", before, marked, after)
    return format_html("{}", text.replace(MARK, ""))
