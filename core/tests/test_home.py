"""The homepage: its texts, the newest items, and the sections that are off."""

import re
from datetime import UTC, datetime, timedelta
from html import unescape

import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.urls import reverse
from django.utils import timezone

from core.hero import render_marked, validate_marked_word
from core.models import Author, SiteSettings
from school.tests.factories import EpisodeFactory, LessonFactory
from tests.utils import fa

pytestmark = pytest.mark.django_db

ALL_ON = {
    f"show_{name}": True for name in ["resume", "publications", "school", "journal", "contact"]
}


@pytest.fixture
def read(client):
    def run(language="fa", **changes):
        SiteSettings(**ALL_ON | changes).save()
        response = client.get(f"/{language}/")
        assert response.status_code == 200
        return unescape(response.content.decode())

    return run


def get_part(page, name):
    found = re.search(rf"<(section|div)[^>]* data-{name}.*?</\1>", page, re.DOTALL)
    return found and found[0]


def get_titles(page, name):
    return re.findall(r"<h3[^>]*><a[^>]*>(.*?)</a></h3>", get_part(page, name))


# The main sentence


@pytest.mark.parametrize(
    ("text", "html"),
    [
        ("a ==b c== d e", "a <em>b c</em>\u00a0d e"),
        ("==a==", "<em>a</em>"),
        ("plain", "plain"),
        ("<b> ==<i>==", "&lt;b&gt; <em>&lt;i&gt;</em>"),
        # A text that was saved without the form still has no marks on the page.
        ("a ==b", "a b"),
        ("==a== ==b==", "a b"),
        ("a ==== b", "a  b"),
    ],
)
def test_marked_word(text, html):
    assert render_marked(text) == html


@pytest.mark.parametrize("text", ["a ==b", "==a== ==b==", "====", "==  =="])
def test_marks_in_a_wrong_place_are_an_error_in_the_panel(client, text):
    with pytest.raises(ValidationError):
        validate_marked_word(text)
    user = get_user_model().objects.create_superuser("fateme", password="test")  # noqa: S106
    client.force_login(user)
    data = {"hero_title_en": text, "podcast_category": "Education"}
    response = client.post(reverse("admin:core_sitesettings_add"), data)
    assert list(response.context["adminform"].form.errors) == ["hero_title_en"]


@pytest.mark.parametrize("language", ["fa", "en"])
def test_main_sentence_has_its_orange_word_in_both_languages(read, language):
    page = read(language, hero_title_fa="زبان، ==بیش== از", hero_title_en="It is ==more== than")
    expected = {"fa": "زبان، <em>بیش</em>\u00a0از", "en": "It is <em>more</em>\u00a0than"}
    assert f">{expected[language]}</h1>" in page


def test_long_introduction_is_only_for_search_engines(read):
    page = read(intro_fa="معرفی بلند")
    assert page.count("معرفی بلند") == 1
    assert '<meta name="description" content="معرفی بلند">' in page


# The two lines about Fateme


@pytest.mark.parametrize("language", ["fa", "en"])
def test_introduction_comes_from_the_default_author(read, language):
    texts = {
        "name_fa": "نام", "role_fa": "نقش", "field_and_degree_fa": "رشته",
        "name_en": "Name", "role_en": "role", "field_and_degree_en": "Degree",
    }  # fmt: skip
    Author.objects.filter(is_default=True).update(**texts)
    part = get_part(read(language), "introduction")
    first, second = {"fa": ("نام، نقش", "رشته"), "en": ("Name, role", "Degree")}[language]
    assert f">{first}</p>" in part
    assert f">{second}</p>" in part


@pytest.mark.parametrize(
    ("changes", "lines"),
    [
        ({"role_en": None, "field_and_degree_en": ""}, ["Name"]),
        ({"role_en": " ", "field_and_degree_en": "Degree"}, ["Name", "Degree"]),
        ({"name_en": "", "role_en": "Role"}, ["Role"]),
        ({"name_en": None, "role_en": None}, None),
    ],
)
def test_empty_parts_of_the_introduction_are_left_out(read, changes, lines):
    """Also when they are written in Persian: English never shows the Persian text."""
    texts = {"name_en": "Name", "role_fa": "نقش", "field_and_degree_fa": "رشته"}
    Author.objects.filter(is_default=True).update(**texts | changes)
    part = get_part(read("en"), "introduction")
    if lines is None:
        assert part is None
    else:
        assert re.findall(r"<p[^>]*>(.*?)</p>", part) == lines
        assert ">None<" not in part


def test_homepage_works_without_the_default_author(read):
    Author.objects.all().delete()
    assert get_part(read(), "introduction") is None


# The newest items


def test_three_newest_published_items_are_shown(read):
    start = datetime(2026, 12, 1, tzinfo=UTC)
    for day in range(4):
        date = start + timedelta(days=day)
        LessonFactory(title_fa=f"L{day}", published_at=date)
        EpisodeFactory(title_fa=f"E{day}", published_at=date)
    for factory in [LessonFactory, EpisodeFactory]:
        factory(title_fa="draft", status="draft")
        factory(title_fa="future", published_at=timezone.now() + timedelta(days=1))
    page = read()
    assert get_titles(page, "lessons") == ["L3", "L2", "L1"]
    assert get_titles(page, "podcast") == ["E3", "E2", "E1"]
    assert "js/audio-player.js" in page


def test_english_shows_only_translated_items(read):
    LessonFactory()
    LessonFactory(title_en="Translated", translated=True)
    EpisodeFactory()
    page = read("en")
    assert get_titles(page, "lessons") == ["Translated"]
    # No title without items.
    assert get_part(page, "podcast") is None
    assert "Podcast</h2>" not in page
    assert "js/audio-player.js" not in page


def test_podcast_title_follows_the_name_of_the_podcast(read):
    EpisodeFactory(translated=True)
    assert "Latest Episodes of the Linguistics School Podcast" in read("en")
    assert "Latest Episodes of the Other Podcast" in read("en", podcast_name_en="Other")


# Sections that are off


@pytest.fixture
def items():
    LessonFactory.create_batch(3)
    EpisodeFactory.create_batch(3)


def test_podcast_switch_hides_only_the_part_of_the_homepage(
    client, items, read, django_assert_num_queries
):
    read()
    # The site settings are in the cache: the author, the lessons and the episodes.
    with django_assert_num_queries(3):
        assert "data-episode" in client.get("/fa/").content.decode()
    page = read(show_podcast_on_home=False)
    with django_assert_num_queries(2):
        client.get("/fa/")
    assert get_part(page, "podcast") is None
    assert len(get_titles(page, "lessons")) == 3
    for path in ["/fa/school/podcast/", "/podcast/feed.xml", "/fa/school/", "/sitemap.xml"]:
        response = client.get(path)
        assert response.status_code == 200
        assert "podcast" in response.content.decode()


def test_school_off_has_no_links_and_no_queries(client, items, read, django_assert_num_queries):
    page = read(show_school=False)
    assert "/school/" not in page
    assert get_part(page, "lessons") is get_part(page, "podcast") is None
    with django_assert_num_queries(1):
        client.get("/fa/")


@pytest.mark.parametrize("language", ["fa", "en"])
def test_resume_button_is_there_only_while_the_resume_is(read, language):
    text = fa("About me") if language == "fa" else "About me"
    assert text in read(language)
    page = read(language, show_resume=False)
    assert text not in page
    assert "/resume/" not in page


@pytest.mark.parametrize("off", ["show_school", "show_resume", "show_contact"])
def test_every_link_of_the_homepage_opens(client, items, read, off):
    links = set(re.findall(r'href="(/(?:fa|en)/[^"#]*)"', read(**{off: False})))
    assert len(links) > 5
    assert {link: client.get(link).status_code for link in links} == dict.fromkeys(links, 200)
