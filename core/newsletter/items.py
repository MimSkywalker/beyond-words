"""The lessons and episodes of a newsletter: which ones can be shown, and how."""

import hashlib
import logging
from io import BytesIO

from django.core.cache import cache
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.utils.text import format_lazy
from django.utils.translation import gettext_lazy as _
from PIL import Image, ImageOps

from core.links import full_url
from core.models import SiteSettings
from core.sections import get_section

LESSON_SIZE = (150, 112)
EPISODE_SIZE = (96, 96)
# Sharp on phones too.
SCALE = 2
CACHE_SECONDS = 3600

logger = logging.getLogger(__name__)


def is_school_on():
    return get_section("school").is_enabled(SiteSettings.load())


def visible_items(newsletter):
    """Return the lessons and the episodes that a reader of this newsletter can open now."""
    if not is_school_on():
        return [], []
    return tuple(
        list(items.published().visible_in(newsletter.language))
        for items in [newsletter.lessons.select_related("topic"), newsletter.episodes.all()]
    )


def find_problems(newsletter):
    """Return a message for every chosen item that a reader could not open now."""
    is_on, problems = is_school_on(), []
    for item in [*newsletter.lessons.all(), *newsletter.episodes.all()]:
        if not is_on:
            reason = _("the linguistics school is turned off")
        elif not item.is_published:
            reason = _("it is not published")
        elif newsletter.language not in item.available_languages():
            reason = _("it is not in the English section")
        else:
            continue
        problems.append(format_lazy("«{title}»: {reason}", title=item.title_fa, reason=reason))
    return problems


def email_image(image, size):
    """Return the full address of a small JPG copy, or nothing if there is no picture.

    Mail programs cannot crop a picture, some cannot open WebP, and a cover is too large for them.
    """
    if not image:
        return ""
    key = hashlib.sha256(f"{image.name} {size}".encode()).hexdigest()[:24]
    name = f"newsletter/{key}.jpg"
    if cache.get(name) is None:
        try:
            if not default_storage.exists(name):
                default_storage.save(name, make_copy(image, size))
        except OSError as error:
            logger.error("No picture was made for an email (%s).", type(error).__name__)
            return ""
        cache.set(name, True, CACHE_SECONDS)
    return full_url(default_storage.url(name))


def make_copy(image, size):
    with image.storage.open(image.name) as file:
        picture = Image.open(file).convert("RGBA")
    # A transparent picture gets the color of the card.
    background = Image.new("RGBA", picture.size, "#FFFFFF")
    picture = Image.alpha_composite(background, picture).convert("RGB")
    picture = ImageOps.fit(picture, [side * SCALE for side in size], Image.Resampling.LANCZOS)
    output = BytesIO()
    picture.save(output, "JPEG", quality=85, optimize=True)
    return ContentFile(output.getvalue())
