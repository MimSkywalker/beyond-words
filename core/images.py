from io import BytesIO

from django.core.files.base import ContentFile
from PIL import Image, ImageOps

MAX_SIDE = 2000

# Phone photos can hold the exact place where they were taken in these blocks.
PRIVATE_BLOCKS = ["exif", "xmp", "XML:com.adobe.xmp", "Raw profile type exif", "photoshop"]

SAVE_OPTIONS = {
    "JPEG": {"quality": 88, "optimize": True, "progressive": True},
    "PNG": {"optimize": True},
    "WEBP": {"quality": 88},
}


def prepare_upload(content):
    """Return a web-friendly copy of an uploaded image, or the same file if it is fine as it is.

    The copy is at most `MAX_SIDE` pixels on each side, upright, and without private metadata.
    """
    content.seek(0)
    image = Image.open(content)
    # Some phones save a photo as "MPO": a JPEG with extra pictures behind the first one.
    file_format = "JPEG" if image.format == "MPO" else image.format
    is_animated = image.format != "MPO" and getattr(image, "is_animated", False)
    is_clean = max(image.size) <= MAX_SIDE and not any(key in image.info for key in PRIVATE_BLOCKS)

    if is_clean or is_animated or file_format not in SAVE_OPTIONS:
        content.seek(0)
        return content

    image = ImageOps.exif_transpose(image)
    if max(image.size) > MAX_SIDE:
        if image.mode == "P":
            # Resizing an image with a color table gives jagged edges.
            image = image.convert("RGBA")
        image.thumbnail((MAX_SIDE, MAX_SIDE), Image.Resampling.LANCZOS)
    icc_profile = image.info.get("icc_profile")
    image.info = {key: value for key, value in image.info.items() if key == "transparency"}

    output = BytesIO()
    image.save(output, format=file_format, icc_profile=icc_profile, **SAVE_OPTIONS[file_format])
    return ContentFile(output.getvalue())
