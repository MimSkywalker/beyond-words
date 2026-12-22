from .markdown import ImageReference, NoReferences
from .models import MediaImage


class SiteFinder(NoReferences):
    """Find the images that a text uses. The language of the page must be active."""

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
