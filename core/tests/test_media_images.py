from io import BytesIO

import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError
from django.urls import reverse
from django.utils import translation
from PIL import Image

from core.finder import SiteFinder
from core.markdown import render_markdown
from core.models import MediaImage
from tests.utils import fa

pytestmark = pytest.mark.django_db


def upload(name="wave.png", size=(80, 40)):
    output = BytesIO()
    Image.new("RGB", size).save(output, format="PNG")
    return SimpleUploadedFile(name, output.getvalue(), content_type="image/png")


def add_image(file_name="wave.png", size=(80, 40), **fields):
    image = MediaImage(image=upload(file_name, size), **fields)
    image.full_clean()
    image.save()
    return image


def render(text, language="fa"):
    return render_markdown(text, language, SiteFinder())


def test_name_comes_from_the_uploaded_file():
    assert add_image("موج صوتی.png").name == "موج صوتی.png"
    assert add_image("a|b[1].png").name == "a-b-1-.png"
    assert add_image("c.png", name="  my   photo.PNG ").name == "my photo.PNG"
    # The stored file can get another name, but the name of the image stays the same.
    assert MediaImage.objects.get(name="موج صوتی.png").image.name.startswith("library/")


def test_size_is_the_size_of_the_prepared_file():
    image = add_image(size=(3000, 1500))
    image.refresh_from_db()
    assert (image.width, image.height) == (2000, 1000)
    assert Image.open(image.image.path).size == (2000, 1000)

    image.image = upload(size=(2400, 2400))
    image.save()
    image.refresh_from_db()
    assert (image.width, image.height, image.name) == (2000, 2000, "wave.png")


def stored_size(image):
    """Read the columns themselves. Loading the image fills an empty size again from the file."""
    return MediaImage.objects.filter(pk=image.pk).values_list("width", "height").get()


@pytest.mark.parametrize(
    ("size", "stored"), [((80, 40), (80, 40)), ((3000, 1500), (2000, 1000))], ids=["small", "large"]
)
def test_size_is_stored_in_the_database(size, stored):
    image = add_image(size=size)
    assert stored_size(image) == stored

    # Replace it with a large image, then with a small one.
    image.image = upload(size=(2400, 2400))
    image.save()
    assert stored_size(image) == (2000, 2000)
    image.image = upload(size=(60, 30))
    image.save()
    assert stored_size(image) == (60, 30)


@pytest.mark.parametrize(
    ("size", "stored"), [((80, 40), (80, 40)), ((3000, 1500), (2000, 1000))], ids=["small", "large"]
)
def test_size_of_a_file_without_a_name_is_stored(size, stored):
    image = MediaImage(name="wave.png")
    image.image.save("wave.png", ContentFile(upload(size=size).read()))
    assert stored_size(image) == stored


def test_two_images_cannot_have_the_same_name():
    add_image("Wave.png")
    with pytest.raises(ValidationError):
        add_image("other.png", name="wave.PNG")
    with pytest.raises(IntegrityError):
        MediaImage(image=upload("wave.png")).save()


@pytest.mark.parametrize("name", ["a]b.png", "a|b.png", "a/b.png", "a\\b.png", "photo", "a.pdf"])
def test_name_that_cannot_work_in_a_text_is_refused(name):
    with pytest.raises(ValidationError) as error:
        add_image(name=name)
    assert set(error.value.message_dict) == {"name"}


@pytest.mark.parametrize("name", ["موج صوتی.png", "موج  صوتی.PNG", "folder/موج صوتی.png"])
def test_text_finds_the_image_by_its_name(name):
    image = add_image("موج صوتی.png", caption_fa="موج", alt_fa="نمودار")
    result = render(f"![[{name}|40]]")
    assert result.warnings == []
    assert result.html == (
        f'<figure><img src="{image.image.url}" alt="نمودار" loading="lazy" width="40" height="20">'
        "<figcaption>موج</figcaption></figure>\n"
    )


def test_accented_name_is_found_in_both_spellings():
    add_image("cafe\u0301.png")
    assert render("![[caf\u00e9.png]]").warnings == []
    assert render("![[cafe\u0301.png]]").warnings == []


def test_english_page_never_shows_the_persian_caption():
    add_image(caption_fa="موج", alt_fa="نمودار")
    english = render("![[wave.png]]", "en").html
    assert 'alt=""' in english
    assert "figcaption" not in english

    MediaImage.objects.update(caption_en="A wave", alt_en="A chart")
    english = render("![[wave.png]]", "en").html
    assert 'alt="A chart"' in english
    assert "<figcaption>A wave</figcaption>" in english


def test_missing_image_shows_nothing_and_warns():
    result = render("![[wave.png]]")
    assert result.html == ""
    with translation.override("fa"):
        assert [str(warning) for warning in result.warnings] == [
            fa("The image “{name}” is not in the image library.").format(name="wave.png")
        ]


def test_images_on_a_storage_service_are_shown(settings):
    add_image()
    settings.MEDIA_URL = "https://files.example.com/media/"
    result = render("![[wave.png]] ![a](https://other.example.com/a.png)")
    assert 'src="https://files.example.com/media/library/wave' in result.html
    assert "other.example.com" not in result.html


ADD_URL = "/admin/core/mediaimage/add/"


@pytest.fixture
def fateme(client):
    user = get_user_model().objects.create_superuser("fateme", password="test")  # noqa: S106
    client.force_login(user)
    return client


def test_admin_uploads_an_image_and_shows_the_code_to_copy(fateme):
    response = fateme.post(ADD_URL, {"image": upload(), "name": "", "caption_fa": "موج"})
    assert response.status_code == 302
    image = MediaImage.objects.get()
    assert (image.name, image.caption_fa) == ("wave.png", "موج")

    for url in [
        reverse("admin:core_mediaimage_changelist"),
        reverse("admin:core_mediaimage_change", args=[image.pk]),
    ]:
        page = fateme.get(url).content.decode()
        assert "![[wave.png]]</code>" in page
        assert f'<img src="{image.image.url}"' in page
        assert fa("code for the text") in page


def test_admin_shows_a_repeated_name_as_a_form_error(fateme):
    add_image()
    response = fateme.post(ADD_URL, {"image": upload(), "name": ""})
    form = response.context["adminform"].form
    assert fa("Another image already has this name.") in str(form.errors)
    assert MediaImage.objects.count() == 1


def test_admin_form_without_a_file_shows_the_error(fateme):
    response = fateme.post(ADD_URL, {"name": ""})
    assert "image" in response.context["adminform"].form.errors
