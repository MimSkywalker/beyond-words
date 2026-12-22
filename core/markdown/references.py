"""What the engine needs to know about the rest of the site: linked items and images."""

from dataclasses import dataclass


@dataclass(frozen=True)
class ImageReference:
    url: str
    width: int | None = None
    height: int | None = None
    alt: str = ""
    caption: str = ""


class NoReferences:
    """Finds nothing. The real finder has the same two methods."""

    def find_link(self, title, warn):
        """Return the URL of the item with this title, or None. Call `warn` with a message."""
        return None

    def find_image(self, name):
        """Return the `ImageReference` with this file name, or None."""
        return None
