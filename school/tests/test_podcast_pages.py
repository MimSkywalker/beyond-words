import re
from datetime import UTC, datetime, timedelta

import pytest
from django.utils import timezone

from core.models import SiteSettings
from core.tests.test_sitemap_and_robots import read_sitemap
from tests.utils import fa

from .factories import EpisodeFactory, FAQFactory, LessonFactory, TopicFactory, image_file

pytestmark = pytest.mark.django_db

FIRST_DAY = datetime(2026, 11, 1, 12, tzinfo=UTC)
DIAGRAM = "```mermaid\nflowchart LR\nA --> B\n```"


@pytest.fixture(autouse=True)
def school_is_on():
    SiteSettings(show_school=True).save()


def make_episodes(count, **fields):
    """Return episodes from old to new, one for each day."""
    return [
        EpisodeFactory(published_at=FIRST_DAY + timedelta(days=day), **fields)
        for day in range(count)
    ]


def hidden_episodes():
    return [
        EpisodeFactory(slug="draft", status="draft"),
        EpisodeFactory(slug="future", published_at=timezone.now() + timedelta(days=1)),
    ]


def episode_page(client, episode, language="fa"):
    return client.get(f"/{language}/school/podcast/{episode.slug}/")


def policies(page):
    return re.findall(r'<meta http-equiv="Content-Security-Policy" content="([^"]+)"', page)


def test_newest_episode_is_apart_and_the_others_are_in_pages(client):
    episodes = make_episodes(22)[::-1]
    hidden_episodes()
    response = client.get("/fa/school/podcast/")
    assert response.context["latest"] == episodes[0]
    assert list(response.context["episodes"]) == episodes[1:21]
    # The number is without the newest one.
    assert "۲۱ قسمت" in response.content.decode()
    second = client.get("/fa/school/podcast/?page=2")
    assert second.context["latest"] == episodes[0]
    assert list(second.context["episodes"]) == episodes[21:]
    assert client.get("/fa/school/podcast/?page=3").status_code == 404


def test_script_gets_only_the_older_episodes(client):
    make_episodes(22)
    path = "/fa/school/podcast/?page=2"
    page = client.get(path).content.decode()
    part = client.get(path, headers={"X-Partial": "1"}).content.decode().strip()
    assert part.startswith("<section") and part.endswith("</section>")
    assert part in page
    title = re.search(r"<title>(.*?)</title>", page, re.DOTALL)[1]
    assert f'data-title="{title}"' in part
    assert 'data-announce="۲۱ قسمت، صفحهٔ ۲ از ۲"' in part


def test_page_without_older_episodes_or_without_any(client):
    page = client.get("/fa/school/podcast/").content.decode()
    assert fa("No episodes yet.") in page
    EpisodeFactory()
    page = client.get("/fa/school/podcast/").content.decode()
    assert "data-latest" in page
    assert "data-live-list" not in page
    # In English there is still nothing.
    assert "No episodes yet." in client.get("/en/school/podcast/").content.decode()


def test_podcast_page_shows_the_settings_and_only_the_links_that_exist(client):
    SiteSettings(
        show_school=True,
        podcast_name_fa="زبان و ما",
        podcast_description_fa="گفت‌وگوهایی کوتاه",
        podcast_castbox_url="https://example.com/castbox",
        podcast_owner_email="owner@example.com",
    ).save()
    page = client.get("/fa/school/podcast/").content.decode()
    assert "زبان و ما" in page and "گفت‌وگوهایی کوتاه" in page
    assert re.findall(r'<a href="(https://example[^"]+)"', page) == ["https://example.com/castbox"]
    # The address is only in the feed.
    assert "owner@example.com" not in page


def test_player_has_the_link_of_the_audio_and_loads_nothing_before_play(client):
    episode = EpisodeFactory(audio_url="https://audio.example.com/a.mp3?x=1&y=2")
    page = episode_page(client, episode).content.decode()
    url = "https://audio.example.com/a.mp3?x=1&amp;y=2"
    tag = re.search(r"<audio[^>]*>", page)[0]
    assert f'src="{url}"' in tag and 'preload="none"' in tag and "controls" in tag
    download = re.search(r"<a [^>]*data-download>", page)[0]
    assert f'href="{url}"' in download
    assert 'target="_blank" rel="noopener"' in download
    assert "۲۴ دقیقه" in page and "قسمت " in page


def test_hidden_episodes_have_no_page(client):
    shown = EpisodeFactory()
    for episode in hidden_episodes():
        assert episode_page(client, episode).status_code == 404
    context = episode_page(client, shown).context
    assert (context["previous_episode"], context["next_episode"]) == (None, None)
    assert not context["related_episodes"]


def test_neighbors_are_by_date_and_the_same_topic_comes_first(client):
    topic = TopicFactory()
    episodes = make_episodes(6)
    for episode in [episodes[0], episodes[1], episodes[3]]:
        episode.topic = topic
        episode.save()
    context = episode_page(client, episodes[3]).context
    assert context["previous_episode"] == episodes[2]
    assert context["next_episode"] == episodes[4]
    assert list(context["related_episodes"]) == [episodes[1], episodes[0], episodes[5]]
    # Without a topic, simply the newest ones.
    context = episode_page(client, episodes[5]).context
    assert context["next_episode"] is None
    assert list(context["related_episodes"]) == episodes[4:1:-1]


def test_untranslated_episode_goes_to_persian_and_is_not_in_the_english_lists(client):
    first, second, third = make_episodes(3)
    for episode in [first, third]:
        episode.show_in_english, episode.body_md_en = True, "Text"
        episode.save()
    response = episode_page(client, second, "en")
    assert (response.status_code, response.url) == (302, f"/fa/school/podcast/{second.slug}/")
    context = client.get("/en/school/podcast/").context
    assert (context["latest"], list(context["episodes"])) == (third, [first])
    context = episode_page(client, third, "en").context
    assert context["previous_episode"] == first
    assert list(context["related_episodes"]) == [first]


def test_empty_parts_are_left_out(client):
    page = episode_page(client, EpisodeFactory(body_md_fa="")).content.decode()
    titles = [
        "About this episode",
        "Frequently asked questions",
        "Previous and next episode",
        "Related episodes",
    ]
    assert not [title for title in titles if fa(title) in page]
    # Without other platforms there is only the feed.
    links = re.search(r"<ul [^>]*data-platforms>.*?</ul>", page, re.DOTALL)[0]
    assert re.findall(r'href="([^"]+)"', links) == ["/podcast/feed.xml"]
    assert fa("Share") in page


def test_questions_of_an_episode(client):
    episode = EpisodeFactory()
    FAQFactory(item=episode, question_fa="چرا؟")
    page = episode_page(client, episode).content.decode()
    assert "چرا؟" in page and "FAQPage" in page


def test_only_an_episode_with_a_diagram_has_a_browser_rule_and_it_lets_audio_play(client):
    episode = EpisodeFactory(body_md_fa=DIAGRAM)
    lesson = LessonFactory(body_md_fa=DIAGRAM)
    [rule] = policies(episode_page(client, episode).content.decode())
    [strict] = policies(client.get(f"/fa/school/lessons/{lesson.slug}/").content.decode())
    assert "media-src 'self'  https:;" in rule
    assert "https:" not in strict
    assert rule.replace(" https:", "") == strict
    # The other pages with a play button have no rule at all.
    for path in ["/fa/school/", "/fa/school/podcast/", f"/fa{episode_path(EpisodeFactory())}"]:
        assert policies(client.get(path).content.decode()) == []


def episode_path(episode):
    return f"/school/podcast/{episode.slug}/"


def test_school_page_shows_the_three_newest_episodes(client):
    episodes = make_episodes(4)[::-1]
    LessonFactory(topic=TopicFactory(slug="syntax"))
    intro = fa("Lessons and a podcast for getting to know linguistics step by step.")
    for path in ["/fa/school/", "/fa/school/topic/syntax/"]:
        response = client.get(path)
        page = response.content.decode()
        assert list(response.context["episodes"]) == episodes[:3]
        assert page.count('<article class="player') == 3
        assert intro in page
        assert 'href="/fa/school/podcast/"' in page
    # Another topic or page of the lessons does not change the podcast.
    part = client.get("/fa/school/", headers={"X-Partial": "1"}).content.decode()
    assert "data-episode" not in part


def test_school_page_without_episodes_does_not_name_the_podcast(client):
    EpisodeFactory()
    hidden_episodes()
    page = client.get("/en/school/").content.decode()
    assert "podcast" not in page.lower()
    assert "Lessons for getting to know linguistics step by step." in page


def test_podcast_is_in_the_sitemap_only_in_its_languages(client):
    def paths():
        return {path for path in read_sitemap(client) if "podcast" in path}

    hidden_episodes()
    assert paths() == set()
    EpisodeFactory(slug="one")
    assert paths() == {"/fa/school/podcast/", "/fa/school/podcast/one/"}
    EpisodeFactory(slug="two", translated=True)
    assert paths() == {
        "/fa/school/podcast/",
        "/en/school/podcast/",
        "/fa/school/podcast/one/",
        "/fa/school/podcast/two/",
        "/en/school/podcast/two/",
    }
    SiteSettings(show_school=False).save()
    assert paths() == set()
    for path in ["/fa/school/podcast/", "/fa/school/podcast/one/"]:
        assert client.get(path).status_code == 404


def test_text_can_link_to_an_episode():
    EpisodeFactory(title_fa="زبان چیست؟", slug="what-is-language")
    lesson = LessonFactory(body_md_fa="[[زبان چیست؟]]")
    assert 'href="/fa/school/podcast/what-is-language/"' in lesson.body_html_fa


def test_text_of_an_episode_can_link_to_a_lesson_and_another_episode():
    options = {"show_in_english": True, "body_md_en": "Text"}
    LessonFactory(title_fa="سازه", title_en="Constituent", slug="constituent", translated=True)
    EpisodeFactory(title_fa="زبان چیست؟", title_en="Language", slug="language", **options)
    options["body_md_en"] = "[[Constituent]] [[Language|the first one]]"
    episode = EpisodeFactory(body_md_fa="[[سازه]] [[زبان چیست؟]]", **options)
    for language in ["fa", "en"]:
        html = getattr(episode, f"body_html_{language}")
        assert f'href="/{language}/school/lessons/constituent/"' in html
        assert f'href="/{language}/school/podcast/language/"' in html


def test_player_and_its_texts_are_in_the_language_of_the_page(client):
    episode = EpisodeFactory(show_in_english=True, body_md_en="Text", duration=timedelta(0, 4210))
    persian = episode_page(client, episode).content.decode()
    english = episode_page(client, episode, "en").content.decode()
    for page in [persian, english]:
        # From left to right in both languages.
        assert re.search(r'<div class="player player-full[^>]* dir="ltr"', page)
        assert 'data-duration="4210"' in page and 'max="4210"' in page
    assert "۱:۱۰:۱۰" in persian and "1:10:10" in english
    for text in ["Play", "Back 15 seconds", "Playback speed", "Volume", "Position in the episode"]:
        assert f'aria-label="{fa(text)}' in persian and f'aria-label="{text}' in english


def test_episode_without_a_logo_shows_the_cover_of_the_podcast(client):
    make_episodes(3)
    page = client.get("/fa/school/podcast/").content.decode()
    assert "data-logo" not in page and page.count("data-no-cover") == 3
    SiteSettings(show_school=True, podcast_cover=image_file((1400, 1400))).save()
    cover = SiteSettings.load().podcast_cover.url
    # The band, the newest one and the two rows.
    assert client.get("/fa/school/podcast/").content.decode().count(cover) == 4
