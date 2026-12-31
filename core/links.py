"""Full addresses for emails. A command has no request, so the domain comes from the settings.

A request could also name another domain, and an email must never carry that one.
"""

from urllib.parse import urljoin

from django.conf import settings
from django.urls import reverse

from .languages import in_language


def full_url(path):
    """Add our domain, unless the address already has one, as with files on a storage service."""
    return urljoin(settings.SITE_URL, path)


def page_url(language, name, *args):
    return full_url(in_language(language, lambda: reverse(name, args=args)))
