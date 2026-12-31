from datetime import UTC, datetime, timedelta
from email.utils import parsedate_to_datetime
from xml.etree import ElementTree

import pytest
from django.utils import timezone

from core.models import SiteSettings
from school.models import Episode

from .factories import EpisodeFactory, image_file

pytestmark = pytest.mark.django_db

URL = "/podcast/feed.xml"
ITUNES = "{http://www.itunes.com/dtds/podcast-1.0.dtd}"
ATOM = "{http://www.w3.org/2005/Atom}"


def save_settings(**fields):
    SiteSettings(**{"show_school": True, "site_name_fa": "فاطمه", **fields}).save()


@pytest.fixture(autouse=True)
def school_is_on():
    save_settings()


def read_feed(client, **options):
    response = client.get(URL, **options)
    assert response.status_code == 200
    assert response["Content-Type"] == "application/rss+xml; charset=utf-8"
    return ElementTree.fromstring(response.content).find("channel")  # noqa: S314


def titles(client):
    return [item.findtext("title") for item in read_feed(client).findall("item")]


def test_podcast_tags(client):
    save_settings(
        podcast_name_fa="زبان & ما",
        podcast_description_fa="گفت‌وگوهایی کوتاه",
        podcast_cover=image_file((1400, 1400), "JPEG"),
        podcast_category="Science/Social Sciences",
        podcast_owner_email="owner@example.com",
    )
    channel = read_feed(client)
    assert channel.findtext("title") == "زبان & ما"
    assert channel.findtext("description") == "گفت‌وگوهایی کوتاه"
    assert channel.findtext("link") == "http://testserver/fa/school/podcast/"
    assert channel.findtext("language") == "fa"
    assert channel.find(f"{ATOM}link").get("href") == f"http://testserver{URL}"
    assert channel.findtext(f"{ITUNES}author") == "فاطمه"
    assert channel.findtext(f"{ITUNES}explicit") == "false"
    assert channel.findtext(f"{ITUNES}owner/{ITUNES}email") == "owner@example.com"
    assert channel.find(f"{ITUNES}category").get("text") == "Science"
    subcategory = channel.find(f"{ITUNES}category/{ITUNES}category")
    assert subcategory.get("text") == "Social Sciences"
    image = SiteSettings.load().podcast_cover.url
    assert channel.find(f"{ITUNES}image").get("href") == f"http://testserver{image}"


def test_empty_settings_give_a_feed_without_the_optional_tags(client):
    channel = read_feed(client)
    assert channel.findtext("title") == channel.findtext("description") == "مدرسهٔ زبان‌شناسی"
    assert channel.find(f"{ITUNES}owner") is None
    assert channel.find(f"{ITUNES}image") is None
    assert channel.find(f"{ITUNES}category").get("text") == "Education"
    assert channel.findall("item") == []


def test_tags_of_an_episode(client):
    episode = EpisodeFactory(
        number=12,
        title_fa="استعاره <در> گفتار",
        summary_fa="آوای /θ/ & <b>",
        slug="metaphor",
        audio_url="https://audio.example.com/قسمت 12.mp3".replace(" ", "%20"),
        cover=image_file((1400, 1400)),
    )
    [item] = read_feed(client).findall("item")
    assert item.findtext("title") == "استعاره <در> گفتار"
    # HTML in XML, so that an app shows the signs as they are.
    assert item.findtext("description") == "آوای /θ/ &amp; &lt;b&gt;"
    assert item.findtext("link") == "http://testserver/fa/school/podcast/metaphor/"
    assert parsedate_to_datetime(item.findtext("pubDate")) == episode.published_at
    assert item.find("enclosure").attrib == {
        "url": "https://audio.example.com/%D9%82%D8%B3%D9%85%D8%AA%2012.mp3",
        "length": "23200000",
        "type": "audio/mpeg",
    }
    assert item.findtext(f"{ITUNES}episode") == "12"
    assert item.findtext(f"{ITUNES}duration") == "1450"
    assert item.findtext(f"{ITUNES}explicit") == "false"
    episode.refresh_from_db()
    assert item.find(f"{ITUNES}image").get("href") == f"http://testserver{episode.cover.url}"


def test_guid_stays_when_the_domain_the_address_and_the_file_change(client, settings):
    settings.ALLOWED_HOSTS = ["testserver", "new.example.com"]

    def read_guid(**options):
        [item] = read_feed(client, **options).findall("item")
        return item.find("guid")

    episode = EpisodeFactory()
    guid = read_guid()
    assert (guid.text, guid.get("isPermaLink")) == (str(episode.guid), "false")
    episode.slug = "new-address"
    episode.audio_url = "https://other.example.com/new.mp3"
    episode.save()
    changed = read_guid(headers={"host": "new.example.com"})
    assert (changed.text, changed.get("isPermaLink")) == (guid.text, "false")


def test_episodes_are_from_new_to_old_and_also_the_untranslated_ones(client):
    first_day = datetime(2026, 11, 1, 12, tzinfo=UTC)
    # More than one page of the site: the feed has all of them.
    for day in range(25):
        EpisodeFactory(title_fa=f"{day}", published_at=first_day + timedelta(days=day))
    assert titles(client) == [str(day) for day in reversed(range(25))]


def test_draft_is_not_in_the_feed(client):
    EpisodeFactory(title_fa="منتشرشده")
    draft = EpisodeFactory(title_fa="پیش‌نویس", status="draft")
    assert titles(client) == ["منتشرشده"]
    draft.status = Episode.Status.PUBLISHED
    draft.save()
    assert set(titles(client)) == {"منتشرشده", "پیش‌نویس"}


def test_episode_with_a_future_date_is_not_in_the_feed(client):
    EpisodeFactory(title_fa="امروز")
    future = EpisodeFactory(title_fa="فردا", published_at=timezone.now() + timedelta(days=1))
    assert titles(client) == ["امروز"]
    future.published_at = timezone.now()
    future.save()
    assert titles(client) == ["فردا", "امروز"]


def test_small_logo_is_left_out(client):
    EpisodeFactory(cover=image_file((1399, 1399)))
    [item] = read_feed(client).findall("item")
    assert item.find(f"{ITUNES}image") is None


def test_description_without_a_summary_is_the_text_without_its_tags(client):
    EpisodeFactory(body_md_fa="**استعاره** چیست؟\n\n" + "واژه " * 2000)
    [item] = read_feed(client).findall("item")
    text = item.findtext("description")
    assert text.startswith("استعاره چیست؟ واژه")
    assert len(text) == 4000


def test_forbidden_character_does_not_break_the_feed(client):
    EpisodeFactory(title_fa="یک\x0bدو", summary_fa="سه\x02")
    assert titles(client) == ["یکدو"]


def test_feed_is_404_while_the_school_is_off(client):
    EpisodeFactory()
    save_settings(show_school=False)
    assert client.get(URL).status_code == 404


def test_feed_needs_few_queries(client, django_assert_max_num_queries):
    for _number in range(5):
        EpisodeFactory(cover=image_file((1400, 1400)))
    with django_assert_max_num_queries(2):
        client.get(URL)
