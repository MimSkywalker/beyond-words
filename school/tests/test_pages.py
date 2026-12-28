import json
import re
from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlsplit

import pytest
from django.utils import timezone

from core.models import Author, SiteSettings
from core.tests.test_sitemap_and_robots import read_sitemap
from resume.tests.factories import PDF, pdf_file
from school.models import LessonAttachment
from tests.utils import fa

from .factories import FAQFactory, LessonFactory, TopicFactory, default_author, image_file

pytestmark = pytest.mark.django_db

FIRST_DAY = datetime(2026, 11, 1, 12, tzinfo=UTC)


@pytest.fixture(autouse=True)
def school_is_on():
    SiteSettings(show_school=True).save()


def make_lessons(count, **fields):
    """Return lessons from old to new, one for each day."""
    return [
        LessonFactory(published_at=FIRST_DAY + timedelta(days=day), **fields)
        for day in range(count)
    ]


def lesson_page(client, lesson, language="fa"):
    return client.get(f"/{language}/school/lessons/{lesson.slug}/")


def test_lessons_are_in_pages_from_new_to_old(client):
    lessons = make_lessons(10)[::-1]
    response = client.get("/fa/school/")
    assert list(response.context["lessons"]) == lessons[:9]
    assert "۱۰ مطلب" in response.content.decode()
    assert 'href="?page=2"' in response.content.decode()
    assert list(client.get("/fa/school/?page=2").context["lessons"]) == lessons[9:]
    assert client.get("/fa/school/?page=3").status_code == 404


def test_single_page_has_no_page_numbers(client):
    make_lessons(9)
    assert "?page=" not in client.get("/fa/school/").content.decode()


def test_topic_page_shows_and_counts_only_its_lessons(client):
    syntax, phonetics = TopicFactory(slug="syntax"), TopicFactory(slug="phonetics")
    make_lessons(10, topic=syntax)
    LessonFactory(topic=phonetics)
    response = client.get("/fa/school/topic/syntax/?page=2")
    assert [lesson.topic for lesson in response.context["lessons"]] == [syntax]
    page = response.content.decode()
    assert "۱۰ مطلب" in page
    assert re.search(r'href="/fa/school/topic/syntax/" aria-current="page"', page)
    assert list(response.context["topics"]) == [syntax, phonetics]
    assert client.get("/fa/school/topic/unknown/").status_code == 404


def test_topic_without_lessons_in_this_language_is_empty_and_not_offered(client):
    LessonFactory(topic=TopicFactory(slug="persian"))
    LessonFactory(topic=TopicFactory(slug="both"), translated=True)
    LessonFactory(topic=TopicFactory(slug="draft"), status="draft")

    def offered(language):
        return [topic.slug for topic in client.get(f"/{language}/school/").context["topics"]]

    assert offered("fa") == ["persian", "both"]
    assert offered("en") == ["both"]
    page = client.get("/en/school/topic/persian/").content.decode()
    assert "No lessons on this topic yet." in page
    assert (
        fa("No lessons on this topic yet.")
        in client.get("/fa/school/topic/draft/").content.decode()
    )

    paths = {path for path in read_sitemap(client) if "/topic/" in path}
    assert paths == {
        "/fa/school/topic/persian/",
        "/fa/school/topic/both/",
        "/en/school/topic/both/",
    }


def test_future_lesson_is_hidden_everywhere(client):
    topic = TopicFactory(slug="syntax")
    lesson = LessonFactory(topic=topic)
    future = LessonFactory(
        topic=topic, slug="future", published_at=timezone.now() + timedelta(days=1)
    )
    for path in ["/fa/school/", "/fa/school/topic/syntax/"]:
        assert list(client.get(path).context["lessons"]) == [lesson]
    context = lesson_page(client, lesson).context
    assert context["next_lesson"] is None
    assert not context["related_lessons"]
    assert lesson_page(client, future).status_code == 404
    assert not any("future" in path for path in read_sitemap(client))
    assert f"/fa/school/lessons/{lesson.slug}/" in read_sitemap(client)


def test_school_that_is_off_has_no_pages(client):
    lesson = LessonFactory(topic=TopicFactory(slug="syntax"), translated=True)
    SiteSettings(show_school=False).save()
    for language in ["fa", "en"]:
        for path in ["", "topic/syntax/", f"lessons/{lesson.slug}/"]:
            assert client.get(f"/{language}/school/{path}").status_code == 404
    assert not any("/school/" in path for path in read_sitemap(client))


def test_untranslated_lesson_goes_to_persian_and_is_not_a_neighbor_in_english(client):
    first, second, third = make_lessons(3, topic=TopicFactory())
    for lesson in [first, third]:
        lesson.show_in_english, lesson.body_md_en = True, "Text"
        lesson.save()
    response = lesson_page(client, second, "en")
    assert (response.status_code, response.url) == (302, f"/fa/school/lessons/{second.slug}/")
    context = lesson_page(client, third, "en").context
    assert context["previous_lesson"] == first
    assert list(context["related_lessons"]) == [first]


def test_neighbors_are_by_date_and_related_lessons_by_topic(client):
    topic = TopicFactory()
    same = make_lessons(5, topic=topic)
    # The same moment as another lesson, from another topic: the later one is newer.
    other = LessonFactory(published_at=same[2].published_at)
    context = lesson_page(client, same[2]).context
    assert (context["previous_lesson"], context["next_lesson"]) == (same[1], other)
    assert list(context["related_lessons"]) == [same[4], same[3], same[1]]
    assert lesson_page(client, same[4]).context["next_lesson"] is None


def test_lesson_without_extras_has_no_empty_sections(client):
    page = lesson_page(client, LessonFactory()).content.decode()
    titles = [
        "On this page",
        "Files to download",
        "Frequently asked questions",
        "Related lessons",
        "Previous and next lesson",
    ]
    assert not [title for title in titles if fa(title) in page]
    assert "ld+json" not in page
    assert fa("Share") in page


def test_contents_point_to_the_headings(client):
    lesson = LessonFactory(body_md_fa="## جریان هوا\n\nمتن\n\n### واک")
    page = lesson_page(client, lesson).content.decode()
    links = re.findall(r'<li data-level="(\d)"><a href="#([^"]+)">([^<]+)</a>', page)
    # Once in the closed box of a small screen, and once beside the text.
    contents = [("2", "جریان هوا"), ("3", "واک")]
    assert [(level, title) for level, _id, title in links] == contents * 2
    assert all(f'id="{target}"' in page for _level, target, _title in links)


def test_files_have_a_size_and_can_be_downloaded(client, settings):
    lesson = LessonFactory(translated=True)
    for number, title_en in enumerate(["Handout", ""]):
        LessonAttachment(
            lesson=lesson, title_fa=f"جزوه {number}", title_en=title_en, file=pdf_file()
        ).save()
    LessonAttachment.objects.update(size=1_887_437)
    page = lesson_page(client, lesson).content.decode()
    assert page.count("فایل PDF\u200f، ۱٫۸ مگابایت") == 2
    path = re.search(r'<a href="([^"]+\.pdf)" download', page)[1]
    assert (settings.MEDIA_ROOT / path.removeprefix("/media/")).read_bytes() == PDF
    # A file without an English title is only on the Persian page.
    english = lesson_page(client, lesson, "en").content.decode()
    assert re.findall(r"PDF file, [\d.]+ MB", english) == ["PDF file, 1.8 MB"]


def test_questions_are_in_order_and_in_the_data_for_search_engines(client):
    lesson = LessonFactory(translated=True)
    FAQFactory(item=lesson, order=2, question_fa="دوم؟", answer_fa="خیر")
    FAQFactory(
        item=lesson,
        order=1,
        question_fa="</script><b>اول؟",
        answer_fa="**بله** & $x$",
        translated=True,
    )
    response = lesson_page(client, lesson)
    page = response.content.decode()
    data = json.loads(re.search(r'ld\+json">(.*?)</script>', page, re.DOTALL)[1])
    assert data["@type"] == "FAQPage"
    assert [item["name"] for item in data["mainEntity"]] == ["</script><b>اول؟", "دوم؟"]
    answer = {"@type": "Answer", "text": "بله & x"}
    assert data["mainEntity"][0]["acceptedAnswer"] == answer
    # The formula of an answer needs its script too.
    assert "content-math.js" in page
    english = lesson_page(client, lesson, "en")
    assert [item.question for item in english.context["questions"]] == ["Question"]


def test_share_links_have_the_full_address_and_the_title(client):
    lesson = LessonFactory(title_fa="نحو & صرف", slug="syntax")
    links = {link.key: link.url for link in lesson_page(client, lesson).context["share_links"]}
    url = "http://testserver/fa/school/lessons/syntax/"
    both = f"نحو & صرف\n{url}"

    def query(key):
        return {name: value[0] for name, value in parse_qs(urlsplit(links[key]).query).items()}

    assert list(links) == ["telegram", "whatsapp", "x", "linkedin", "email"]
    assert query("telegram") == query("x") == {"url": url, "text": "نحو & صرف"}
    assert query("whatsapp") == {"text": both}
    assert query("linkedin") == {"url": url}
    assert query("email") == {"subject": "نحو & صرف", "body": both}


def test_word_count_and_reading_time_are_shown(client):
    page = lesson_page(client, LessonFactory(body_md_fa="واژه " * 1240)).content.decode()
    assert "۱٬۲۴۰" in page
    assert "۷ دقیقه" in page


@pytest.mark.parametrize("path", ["", "?page=2", "topic/syntax/", "topic/syntax/?page=2"])
def test_script_gets_only_the_list_of_the_page(client, path):
    make_lessons(10, topic=TopicFactory(slug="syntax", name_fa="نحو"))
    page = client.get(f"/fa/school/{path}")
    part = client.get(f"/fa/school/{path}", headers={"X-Partial": "1"})
    text = part.content.decode().strip()
    assert text.startswith("<section") and text.endswith("</section>")
    assert text in page.content.decode()
    assert "X-Partial" in page["Vary"] and "X-Partial" in part["Vary"]
    title = re.search(r"<title>(.*?)</title>", page.content.decode(), re.DOTALL)[1]
    assert re.search(r'data-title="(.*?)"', text, re.DOTALL)[1] == title
    topic = "topic/syntax/" if "topic" in path else ""
    assert f'data-language-url="/en/school/{topic}"' in text
    number = "۲" if "page" in path else "۱"
    assert f'data-announce="۱۰ مطلب، صفحهٔ {number} از ۲"' in text


def test_script_gets_the_same_error_as_a_visitor(client):
    for path in ["?page=2", "topic/unknown/"]:
        response = client.get(f"/fa/school/{path}", headers={"X-Partial": "1"})
        assert response.status_code == 404


@pytest.mark.parametrize("language", ["fa", "en"])
def test_author_is_shown_with_only_a_name(client, language):
    author = default_author()
    Author.objects.update(role_fa="", role_en="", bio_fa="", bio_en="")
    lesson = LessonFactory(translated=True)
    page = lesson_page(client, lesson, language).content.decode()
    card = re.search(r"<section[^>]+data-author>.*?</section>", page, re.DOTALL)[0]
    assert getattr(author, f"name_{language}") in card
    assert "<p" not in card


def test_order_of_the_parts_of_a_lesson(client):
    first, second = make_lessons(2)
    FAQFactory(item=second)
    page = lesson_page(client, second).content.decode()
    parts = ["prose-lead", "data-faq", "data-share-box", "data-author", 'rel="prev"']
    places = [page.index(part) for part in parts]
    assert places == sorted(places)


def test_arch_is_only_for_a_lesson_without_a_cover(client):
    with_cover = LessonFactory(cover=image_file())
    without_cover = LessonFactory()
    with_cover.refresh_from_db()

    def top(lesson):
        page = lesson_page(client, lesson).content.decode()
        return page[page.index("data-band") : page.index("prose-lead")]

    assert with_cover.cover.url in top(with_cover)
    assert "data-no-cover" not in top(with_cover)
    assert "<img" not in top(without_cover)
    assert "data-no-cover" in top(without_cover)
