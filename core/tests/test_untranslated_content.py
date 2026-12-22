import re

import pytest

from core.models import SiteSettings
from tests.testapp.factories import ArticleFactory
from tests.testapp.models import Article

pytestmark = [pytest.mark.django_db, pytest.mark.urls("tests.testapp.root_urls")]

PERSIAN = re.compile(r"[\u0600-\u06FF]")


@pytest.fixture(autouse=True)
def journal_is_on():
    SiteSettings(show_journal=True).save()


def alternates(page):
    return re.findall(r'<link rel="alternate" hreflang="(\w+)" href="([^"]+)">', page)


def switch_url(page):
    return re.search(r'<a href="([^"]+)"[^>]*data-language-switch>', page)[1]


def visible_part(page):
    """The page without the language switch, which is always written in the other language."""
    return re.sub(r"<a [^>]*data-language-switch>.*?</a>", "", page)


def test_lists_show_only_items_of_the_current_language(client):
    ArticleFactory(title_en="Only Persian", title_fa="فقط فارسی")
    ArticleFactory(title_en="Both", title_fa="هر دو", translated=True)
    ArticleFactory(title_en="Draft", translated=True, status=Article.Status.DRAFT)

    english = client.get("/en/articles/")
    assert [item.title_en for item in english.context["object_list"]] == ["Both"]
    persian = client.get("/fa/articles/")
    assert {item.title_en for item in persian.context["object_list"]} == {"Only Persian", "Both"}


def test_untranslated_item_redirects_from_english_to_persian(client):
    ArticleFactory(slug="syntax", body_md_en="Written, but the box is off")
    response = client.get("/en/articles/syntax/")
    assert response.status_code == 302
    assert response.url == "/fa/articles/syntax/"

    page = client.get("/fa/articles/syntax/").content.decode()
    assert alternates(page) == [("fa", "http://testserver/fa/articles/syntax/")]
    # There is no English version, so the switch goes to the section.
    assert switch_url(page) == "/en/journal/"


@pytest.mark.parametrize(("language", "other"), [("fa", "en"), ("en", "fa")])
def test_translated_item_exists_in_both_languages(client, language, other):
    ArticleFactory(slug="syntax", translated=True)
    page = client.get(f"/{language}/articles/syntax/").content.decode()
    assert alternates(page) == [
        ("fa", "http://testserver/fa/articles/syntax/"),
        ("en", "http://testserver/en/articles/syntax/"),
    ]
    assert switch_url(page) == f"/{other}/articles/syntax/"


@pytest.mark.parametrize("language", ["fa", "en"])
def test_drafts_and_unknown_items_are_not_found(client, language):
    ArticleFactory(slug="draft", status=Article.Status.DRAFT)
    assert client.get(f"/{language}/articles/draft/").status_code == 404
    assert client.get(f"/{language}/articles/unknown/").status_code == 404


def test_item_is_not_found_while_its_section_is_off(client):
    ArticleFactory(slug="syntax")
    SiteSettings(show_journal=False).save()
    assert client.get("/fa/articles/syntax/").status_code == 404
    assert client.get("/fa/articles/").status_code == 404


def test_english_pages_have_no_persian_text_when_optional_fields_are_empty(client):
    ArticleFactory(
        slug="syntax",
        translated=True,
        title_en="Syntax",
        summary_fa="خلاصهٔ فارسی",
        seo_title_fa="عنوان سئو",
        seo_description_fa="توضیح سئو",
    )
    list_page = client.get("/en/articles/").content.decode()
    detail_page = client.get("/en/articles/syntax/").content.decode()
    for page in [list_page, detail_page]:
        assert not PERSIAN.search(visible_part(page))
        # The empty summary is not rendered at all; only the text itself is a paragraph.
        article = re.search(r"<article\b.*?</article>", page, re.DOTALL)[0]
        paragraphs = re.findall(r"<p\b[^>]*>(.*?)</p>", article, re.DOTALL)
        texts = {" ".join(re.sub(r"<[^>]+>|\|", " ", text).split()) for text in paragraphs}
        assert texts <= {"English text", "December 9, 2026 1 min read"}
    assert "<title>Syntax | Fateme Ebrahimipur</title>" in detail_page
    assert 'name="description"' not in detail_page

    persian_page = client.get("/fa/articles/syntax/").content.decode()
    assert "<title>عنوان سئو | " in persian_page
    assert '<meta name="description" content="توضیح سئو">' in persian_page
    assert "<p>خلاصهٔ فارسی</p>" in persian_page


def test_english_summary_is_used_as_the_description(client):
    ArticleFactory(slug="syntax", translated=True, summary_en="About syntax", summary_fa="خلاصه")
    page = client.get("/en/articles/syntax/").content.decode()
    assert '<meta name="description" content="About syntax">' in page
    assert "<p>About syntax</p>" in page
    assert "December 9, 2026" in page
    assert "1 min read" in page
    assert "About syntax</p>" in client.get("/en/articles/").content.decode()
