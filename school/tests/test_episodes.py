from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db import IntegrityError

from core.models import SiteSettings
from core.validators import validate_episode_logo, validate_podcast_cover
from school.models import Episode
from school.platforms import platform_links
from tests.utils import fa

from .factories import EpisodeFactory, image_file
from .test_admin import QUESTIONS, rows

pytestmark = pytest.mark.django_db

ADD_URL = "/admin/school/episode/add/"
AUDIO = {
    "audio_url": "https://audio.example.com/1.mp3",
    "duration": "0:24:10",
    "file_size": 23_200_000,
}


@pytest.fixture
def fateme(client):
    user = get_user_model().objects.create_superuser("fateme", password="test")  # noqa: S106
    client.force_login(user)
    return client


def episode_data(**changes):
    return {
        "number": 1,
        "status": "draft",
        "title_fa": "زبان چیست؟",
        "title_en": "What Is Language?",
        "body_md_fa": "متن",
        **rows(QUESTIONS, []),
        **changes,
    }


def upload(size, file_format="PNG"):
    file = image_file(size, file_format)
    return SimpleUploadedFile(file.name, file.read(), f"image/{file_format.lower()}")


def messages_of(response):
    return [str(message) for message in response.context["messages"]]


def test_guid_never_changes():
    episode = EpisodeFactory()
    guid = episode.guid
    assert guid != EpisodeFactory().guid
    episode.slug = "another-address"
    episode.audio_url = "https://other.example.com/new.mp3"
    episode.number, episode.title_fa = 99, "عنوان تازه"
    episode.save()
    episode.refresh_from_db()
    assert episode.guid == guid


def test_new_episode_gets_the_next_number_and_has_persian_labels(fateme):
    EpisodeFactory(number=7)
    response = fateme.get(ADD_URL)
    assert response.context["adminform"].form.initial["number"] == 8
    html = response.content.decode()
    names = ["episode number", "episode logo", "link of the audio file", "episode on Castbox"]
    assert all(fa(name) in html for name in names)
    # The logo is square, unlike the cover of the other texts.
    assert "۱۶۰۰ در ۸۱۶ پیکسل" not in html
    assert "guid" not in html


def test_draft_can_be_saved_without_audio_but_not_published(fateme):
    assert fateme.post(ADD_URL, episode_data()).status_code == 302
    url = f"/admin/school/episode/{Episode.objects.get().pk}/change/"
    response = fateme.post(url, episode_data(status="published"))
    errors = response.context["adminform"].form.errors
    assert set(errors) == set(Episode.AUDIO_FIELDS)
    response = fateme.post(url, episode_data(status="published", **AUDIO))
    assert response.status_code == 302
    episode = Episode.objects.get()
    assert episode.is_published
    assert episode.duration == timedelta(minutes=24, seconds=10)


@pytest.mark.parametrize("name", Episode.AUDIO_FIELDS)
def test_database_refuses_a_published_episode_without_audio(name):
    with pytest.raises(IntegrityError):
        EpisodeFactory(**{name: "" if name == "audio_url" else None})


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("audio_url", "ftp://audio.example.com/1.mp3"),
        ("audio_url", "javascript:alert(1)"),
        ("duration", "0"),
        ("file_size", 0),
        ("number", 0),
    ],
)
def test_wrong_values_are_refused(fateme, name, value):
    response = fateme.post(ADD_URL, episode_data(**{**AUDIO, name: value}))
    assert set(response.context["adminform"].form.errors) == {name}


def test_link_without_https_gives_a_warning(fateme):
    data = episode_data(**{**AUDIO, "audio_url": "http://audio.example.com/1.mp3"})
    messages = messages_of(fateme.post(ADD_URL, data, follow=True))
    assert any("https://" in message for message in messages)


def test_small_logo_is_saved_with_a_warning(fateme):
    warning = fa(
        "The logo is smaller than 1400 pixels. The site shows it, but podcast apps "
        "will show the podcast cover for this episode."
    )
    data = episode_data(cover=upload((600, 600)))
    assert warning in messages_of(fateme.post(ADD_URL, data, follow=True))
    episode = Episode.objects.get()
    assert episode.cover_side == 600

    url = f"/admin/school/episode/{episode.pk}/change/"
    # Not again when something else is saved.
    assert warning not in messages_of(fateme.post(url, episode_data(), follow=True))
    data = episode_data(cover=upload((1400, 1400)))
    assert warning not in messages_of(fateme.post(url, data, follow=True))


def test_wrong_logo_is_refused_in_the_form(fateme):
    response = fateme.post(ADD_URL, episode_data(cover=upload((800, 408))))
    assert set(response.context["adminform"].form.errors) == {"cover"}


@pytest.mark.parametrize(
    ("size", "file_format", "logo", "cover"),
    [
        ((1399, 1399), "PNG", None, "too_small"),
        ((1400, 1400), "JPEG", None, None),
        ((3000, 3000), "PNG", None, None),
        ((3001, 3001), "PNG", "too_large", "too_large"),
        ((1500, 1400), "PNG", "not_square", "not_square"),
        ((1400, 1400), "WEBP", "wrong_format", "wrong_format"),
    ],
)
def test_rules_for_the_logo_and_the_podcast_cover(size, file_format, logo, cover):
    file = image_file(size, file_format)
    for validate, code in [(validate_episode_logo, logo), (validate_podcast_cover, cover)]:
        if code is None:
            validate(file)
        else:
            with pytest.raises(ValidationError) as error:
                validate(file)
            assert error.value.code == code


def test_podcast_settings_are_saved_and_the_cover_is_checked(fateme):
    url = "/admin/core/sitesettings/add/"
    data = {"podcast_name_fa": "پادکست من", "podcast_category": "Education"}
    response = fateme.post(url, data | {"podcast_cover": upload((1000, 1000))})
    assert set(response.context["adminform"].form.errors) == {"podcast_cover"}
    response = fateme.post(url, data | {"podcast_cover": upload((3000, 3000))})
    assert response.status_code == 302
    cover = SiteSettings.objects.get().podcast_cover
    # Made smaller like every upload, but still large enough for the apps.
    assert cover.width == 2000


def test_empty_podcast_name_is_the_name_of_the_school():
    assert SiteSettings().podcast_title == fa("Linguistics School")
    assert SiteSettings(podcast_name_fa="نام").podcast_title == "نام"


def test_episode_link_wins_over_the_one_of_the_podcast():
    site_settings = SiteSettings(
        podcast_castbox_url="https://example.com/podcast",
        podcast_telegram_url="https://example.com/channel",
    )
    episode = EpisodeFactory.build(castbox_url="https://example.com/episode")

    def links(*args):
        return {link["platform"].key: link["url"] for link in platform_links(*args)}

    assert links(site_settings) == {
        "castbox": "https://example.com/podcast",
        "telegram": "https://example.com/channel",
    }
    assert links(site_settings, episode) == {
        "castbox": "https://example.com/episode",
        "telegram": "https://example.com/channel",
    }
