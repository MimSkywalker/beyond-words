from django.utils.translation import get_language

from .markdown import ImageReference, NoReferences
from .models import MediaImage
from .wikilinks import LinkIndex, find_url


class SiteFinder(NoReferences):
    """Find the items and images that a text uses. The language of the page must be active.

    Give the same `index` to many finders to read the titles only once.
    """

    def __init__(self, current=None, index=None):
        self.current = current
        self.index = index or LinkIndex()

    def find_link(self, title, warn):
        return find_url(title, get_language(), self.index, warn, self.current)

    def find_image(self, name):
        image = MediaImage.objects.with_name(name)
        if image is None:
            return None
        return ImageReference(
            url=image.image.url,
            width=image.width,
            height=image.height,
            alt=image.alt or "",
            caption=image.caption or "",
        )
