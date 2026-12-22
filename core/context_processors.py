from django.urls import reverse
from django.utils import timezone

from .languages import in_language, language_context, other_language, same_page_urls
from .models import SiteSettings
from .sections import enabled_sections


def site(request):
    """Give every template the site settings, the menu and the language switch."""
    site_settings = SiteSettings.load()
    home_url = in_language(other_language(), lambda: reverse("core:home"))
    return {
        "site": site_settings,
        "menu": enabled_sections(site_settings),
        "now": timezone.now(),
        **language_context(request, same_page_urls(request), fallback_url=home_url),
    }
