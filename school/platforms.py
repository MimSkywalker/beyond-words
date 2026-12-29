"""The places where the podcast can also be heard, in the order of the pages and the admin."""

from dataclasses import dataclass

from django.utils.functional import Promise
from django.utils.translation import gettext_lazy as _


@dataclass(frozen=True)
class Platform:
    """`Episode` has a field `<key>_url`, and `SiteSettings` has `podcast_<key>_url`."""

    key: str
    label: str | Promise
    # The name of a Lucide icon.
    icon: str = "headphones"


PLATFORMS = [
    Platform("castbox", "Castbox"),
    Platform("telegram", _("Telegram"), "send"),
    Platform("apple_podcasts", "Apple Podcasts"),
    Platform("spotify", "Spotify"),
]


def platform_links(site_settings, episode=None):
    """Return the platforms that have a link. An episode without its own link uses the podcast's."""
    links = []
    for platform in PLATFORMS:
        url = getattr(episode, f"{platform.key}_url", "") or getattr(
            site_settings, f"podcast_{platform.key}_url"
        )
        if url:
            links.append({"platform": platform, "url": url})
    return links
