from datetime import UTC, datetime, timedelta

import pytest
from django.utils import timezone, translation

from core.models import SiteSettings
from tests.testapp.factories import ArticleFactory
from tests.testapp.models import Article

pytestmark = [pytest.mark.django_db, pytest.mark.urls("tests.testapp.root_urls")]


@pytest.fixture(autouse=True)
def journal_is_on():
    SiteSettings(show_journal=True).save()


def html(text, language="fa"):
    """Save a new item with this text and return its HTML."""
    article = ArticleFactory(**{f"body_md_{language}": text})
    return getattr(article, f"body_html_{language}").strip()


def link(slug, text, language="fa"):
    return f'<p><a href="/{language}/articles/{slug}/">{text}</a></p>'


@pytest.mark.parametrize(
    "title",
    [
        "نظریهٔ زبان\u200cشناسی",
        "نظریهٔ زبان شناسی",
        " نظریهٔ  زبان\u200cشناسي ",
        "Theory of Linguistics",
        "theory of LINGUISTICS",
    ],
)
def test_title_is_found_in_either_language(title):
    ArticleFactory(
        slug="theory", title_fa="نظریهٔ زبان\u200cشناسی", title_en="Theory of Linguistics"
    )
    assert html(f"[[{title}|متن]]") == link("theory", "متن")


def test_arabic_letters_in_the_title_match_persian_ones():
    ArticleFactory(slug="book", title_fa="كتاب نحوي")
    assert html("[[کتاب نحوی]]") == link("book", "کتاب نحوی")


def test_heading_part_is_ignored_but_a_title_can_have_the_sign():
    ArticleFactory(slug="syntax", title_fa="نحو")
    ArticleFactory(slug="sharp", title_fa="نحو#۲")
    assert html("[[نحو#تیتر]]") == link("syntax", "نحو")
    assert html("[[نحو#تیتر|متن]]") == link("syntax", "متن")
    assert html("![[نحو#تیتر]]") == link("syntax", "نحو")
    assert html("[[نحو#۲]]") == link("sharp", "نحو#۲")
    assert html("[[صرف#تیتر]]") == "<p>صرف</p>"


def test_link_goes_to_the_page_language_only_if_the_item_exists_there():
    ArticleFactory(slug="both", title_en="Both", translated=True)
    ArticleFactory(slug="persian", title_en="Only Persian")
    assert html("[[Both]]", "en") == link("both", "Both", "en")
    assert html("[[Only Persian]]", "en") == "<p>Only Persian</p>"
    assert html("[[Only Persian]]") == link("persian", "Only Persian")


@pytest.mark.parametrize(
    "fields",
    [
        {"status": Article.Status.DRAFT},
        {"published_at": timezone.now() + timedelta(days=1)},
    ],
)
def test_items_without_a_public_page_are_plain_text(fields):
    ArticleFactory(title_fa="نحو", **fields)
    assert html("[[نحو]]") == "<p>نحو</p>"


def test_items_of_a_section_that_is_off_are_plain_text():
    ArticleFactory(title_fa="نحو")
    SiteSettings(show_journal=False).save()
    assert html("[[نحو]]") == "<p>نحو</p>"


def test_same_title_links_to_the_first_published_item_and_warns():
    ArticleFactory(slug="new", title_fa="نحو", published_at=datetime(2026, 5, 1, tzinfo=UTC))
    ArticleFactory(slug="old", title_fa="نحو", published_at=datetime(2026, 1, 1, tzinfo=UTC))
    article = ArticleFactory(body_md_fa="[[نحو]] [[نحو]]", body_md_en="[[نحو]]")
    assert article.body_html_fa.count("/articles/old/") == 2
    with translation.override("fa"):
        [warning] = map(str, article.text_warnings)
    assert warning.index("(old)") < warning.index("(new)")
    assert "[[new|نحو]]" in warning

    # The address chooses the other one, without a warning.
    article = ArticleFactory(body_md_fa="[[new|نحو]]")
    assert article.body_html_fa.strip() == link("new", "نحو")
    assert article.text_warnings == []


def test_title_wins_over_the_address_of_another_item():
    # The item with the matching address is older, and still does not get the link.
    ArticleFactory(
        slug="syntax",
        title_fa="صرف",
        title_en="Morphology",
        published_at=datetime(2026, 1, 1, tzinfo=UTC),
    )
    ArticleFactory(slug="second", title_fa="نحو", title_en="Syntax")
    assert html("[[Syntax]]") == link("second", "Syntax")
    assert html("[[syntax]]") == link("second", "syntax")


def test_item_whose_two_titles_are_the_same_is_not_a_repetition():
    ArticleFactory(slug="ipa", title_fa="IPA", title_en="ipa")
    article = ArticleFactory(body_md_fa="[[IPA]]")
    assert article.body_html_fa.strip() == link("ipa", "IPA")
    assert article.text_warnings == []


def test_item_never_links_to_itself():
    article = ArticleFactory(slug="syntax", title_fa="نحو", body_md_fa="[[نحو]] [[syntax]]")
    article.save()
    assert article.body_html_fa == "<p>نحو syntax</p>\n"


def test_titles_are_read_only_when_a_text_has_a_link(django_assert_num_queries):
    article = ArticleFactory()
    with django_assert_num_queries(1):
        article.save()
