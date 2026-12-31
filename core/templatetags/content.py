from django import template
from django.conf import settings

from core.hero import render_marked

register = template.Library()

register.filter("orange_word", render_marked)


@register.simple_tag
def media_source():
    """Return the address of the uploaded files if they are on a storage service, or nothing."""
    return "" if settings.MEDIA_URL.startswith("/") else settings.MEDIA_URL
