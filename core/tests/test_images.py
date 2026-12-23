from io import BytesIO
from types import SimpleNamespace

import pytest
from django.core.files.base import ContentFile
from PIL import Image

from core.fields import PreparedImageField
from core.images import prepare_upload

ORIENTATION = 0x0112
MAKE = 0x010F


def make_image(size, file_format="JPEG", mode="RGB", **options):
    output = BytesIO()
    Image.new(mode, size).save(output, format=file_format, **options)
    return ContentFile(output.getvalue(), name="photo")


@pytest.mark.parametrize("file_format", ["JPEG", "PNG", "WEBP"])
@pytest.mark.parametrize(
    ("size", "expected"),
    [((3000, 1500), (2000, 1000)), ((1000, 4000), (500, 2000)), ((2001, 2001), (2000, 2000))],
)
def test_large_image_is_made_smaller(file_format, size, expected):
    result = Image.open(prepare_upload(make_image(size, file_format)))
    assert result.size == expected
    assert result.format == file_format


def test_small_clean_image_is_not_touched():
    content = make_image((2000, 800))
    original = content.read()
    result = prepare_upload(content)
    assert result is content
    assert result.read() == original


def test_photo_is_turned_upright_and_loses_private_metadata():
    exif = Image.Exif()
    exif[ORIENTATION] = 6  # The camera was held on its side.
    exif[MAKE] = "Private phone"
    result = Image.open(prepare_upload(make_image((400, 200), exif=exif)))
    assert result.size == (200, 400)
    assert dict(result.getexif()) == {}
    assert "exif" not in result.info


def test_transparency_is_kept():
    result = Image.open(prepare_upload(make_image((2400, 100), "PNG", mode="RGBA")))
    assert result.mode == "RGBA"
    assert result.getpixel((0, 0))[3] == 0


def test_large_image_with_a_color_table_is_made_smaller():
    result = Image.open(prepare_upload(make_image((2400, 100), "PNG", mode="P")))
    assert result.width == 2000


def test_animation_is_not_touched():
    output = BytesIO()
    frames = [Image.new("RGB", (2100, 10), color) for color in ["red", "blue"]]
    frames[0].save(output, format="GIF", save_all=True, append_images=frames[1:])
    content = ContentFile(output.getvalue())
    assert prepare_upload(content) is content


def test_image_field_prepares_the_file_before_storing_it(settings):
    field = PreparedImageField(upload_to="photos")
    field.set_attributes_from_name("photo")
    file = field.attr_class(SimpleNamespace(photo=""), field, "")
    file.save("big.jpg", make_image((3000, 1500)), save=False)

    assert file.name == "photos/big.jpg"
    assert Image.open(settings.MEDIA_ROOT / file.name).size == (2000, 1000)
