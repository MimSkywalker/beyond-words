import re
from functools import cache

from django import template
from django.conf import settings
from django.utils.html import format_html
from django.utils.safestring import mark_safe

register = template.Library()

ICONS = settings.BASE_DIR / "static/vendor/lucide"


@cache
def read_shapes(name):
    """Return what is inside the <svg> of a Lucide icon."""
    source = (ICONS / f"{name}.svg").read_text(encoding="utf-8")
    shapes = re.search(r"<svg[^>]*>(.*)</svg>", source, re.DOTALL)[1]
    # These files are part of the project, so they are safe.
    return mark_safe(" ".join(shapes.split()))  # noqa: S308


@register.simple_tag
def icon(name, classes="size-6"):
    """Put a Lucide icon in the page. It is hidden from screen readers, so its link needs a name."""
    return format_html(
        '<svg class="icon {}" viewBox="0 0 24 24" aria-hidden="true">{}</svg>',
        classes,
        read_shapes(name),
    )
