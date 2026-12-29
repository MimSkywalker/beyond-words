from django.core.exceptions import ValidationError
from django.utils.translation import gettext as _
from PIL import Image

from .formatting import format_digits

MAX_PDF_MEGABYTES = 5
MAX_ATTACHMENT_MEGABYTES = 20
PDF_START = b"%PDF-"
PDF_END = b"%%EOF"
# Some programs write a few more bytes after the end mark.
PDF_END_AREA = 1024

# What podcast apps accept. Some phones save a photo as "MPO", which is stored as a JPEG.
PODCAST_IMAGE_FORMATS = ["JPEG", "MPO", "PNG"]
PODCAST_IMAGE_MIN, PODCAST_IMAGE_MAX = 1400, 3000


def validate_attachment(file):
    """Accept a larger PDF file, because a handout can have many pictures."""
    validate_pdf(file, limit=MAX_ATTACHMENT_MEGABYTES)


def validate_pdf(file, limit=MAX_PDF_MEGABYTES):
    """Accept only a complete PDF file of a reasonable size.

    This finds a renamed or cut-off file. It does not prove that every page can be opened.
    """
    # A file that is already saved was checked when it was uploaded, and may be gone since then.
    if getattr(file, "_committed", False):
        return
    if file.size > limit * 1024 * 1024:
        raise ValidationError(
            _("The file is too large. The limit is %(limit)s megabytes."),
            code="too_large",
            params={"limit": format_digits(limit)},
        )

    file.seek(0)
    start = file.read(len(PDF_START))
    file.seek(max(0, file.size - PDF_END_AREA))
    end = file.read()
    file.seek(0)
    if not file.name.lower().endswith(".pdf") or start != PDF_START:
        raise ValidationError(_("This is not a PDF file."), code="not_pdf")
    if PDF_END not in end:
        raise ValidationError(
            _("This PDF file is not complete. Save it again and upload the new file."),
            code="incomplete",
        )


def validate_podcast_cover(file):
    """Accept only an image that every podcast app accepts as the cover of a podcast."""
    size = validate_episode_logo(file)
    if size is not None and size < PODCAST_IMAGE_MIN:
        raise ValidationError(
            _("The image is too small. Each side must be at least %(limit)s pixels."),
            code="too_small",
            params={"limit": format_digits(PODCAST_IMAGE_MIN)},
        )


def validate_episode_logo(file):
    """Accept a square JPG or PNG image that is not too large, and return its side in pixels.

    A small logo is fine for the site. The feed leaves it out (see `school.feeds`).
    """
    # An image that is already saved was checked when it was uploaded.
    if getattr(file, "_committed", False):
        return None
    file.seek(0)
    image = Image.open(file)
    file_format, (width, height) = image.format, image.size
    file.seek(0)
    if file_format not in PODCAST_IMAGE_FORMATS:
        raise ValidationError(_("The image must be a JPG or PNG file."), code="wrong_format")
    if width != height:
        raise ValidationError(
            _("The image must be square: its width and height must be the same."),
            code="not_square",
        )
    if width > PODCAST_IMAGE_MAX:
        raise ValidationError(
            _("The image is too large. Each side can be at most %(limit)s pixels."),
            code="too_large",
            params={"limit": format_digits(PODCAST_IMAGE_MAX)},
        )
    return width
