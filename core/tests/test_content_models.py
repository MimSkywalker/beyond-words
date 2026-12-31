from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone, translation

from tests.testapp.factories import ArticleFactory
from tests.testapp.models import Article
from tests.utils import fa

pytestmark = pytest.mark.django_db


def test_slug_comes_from_the_english_title_and_is_unique():
    slugs = [ArticleFactory(title_en="What is Syntax?").slug for _ in range(3)]
    assert slugs == ["what-is-syntax", "what-is-syntax-2", "what-is-syntax-3"]


def test_long_slugs_stay_unique_within_the_length_limit():
    slugs = [ArticleFactory(title_en="a" * 150).slug for _ in range(2)]
    assert slugs == ["a" * 100, "a" * 98 + "-2"]


def test_slug_stays_the_same_when_the_title_changes():
    article = ArticleFactory(title_en="First title")
    article.title_en = "Second title"
    article.save()
    assert article.slug == "first-title"


def test_slug_cannot_be_made_without_latin_letters():
    with pytest.raises(ValueError, match="English title"):
        ArticleFactory(title_en="")
    with pytest.raises(ValidationError) as error:
        ArticleFactory.build(title_en="زبان").full_clean()
    assert set(error.value.message_dict) == {"title_en"}


@pytest.mark.parametrize("field", ["title_fa", "title_en"])
def test_both_titles_are_required(field):
    with pytest.raises(ValidationError) as error:
        ArticleFactory.build(**{field: ""}).full_clean()
    assert field in error.value.message_dict


@pytest.mark.parametrize("body", [None, "", "  \n "])
def test_english_box_needs_an_english_text(body):
    article = ArticleFactory.build(show_in_english=True, body_md_en=body)
    with pytest.raises(ValidationError) as error:
        article.full_clean()
    assert set(error.value.message_dict) == {"show_in_english"}

    article.body_md_en = "English text"
    article.full_clean()


def test_english_text_alone_does_not_show_the_item_in_english():
    ArticleFactory(body_md_en="English text")
    translated = ArticleFactory(translated=True)
    assert list(Article.objects.visible_in("en")) == [translated]
    assert Article.objects.visible_in("fa").count() == 2


def test_publication_date_is_filled_once():
    article = ArticleFactory(status=Article.Status.DRAFT, published_at=None)
    assert article.published_at is None
    assert not article.is_published

    article.status = Article.Status.PUBLISHED
    article.save()
    first_date = article.published_at
    assert timezone.now() - first_date < timedelta(minutes=1)
    assert article.is_published

    article.save()
    assert article.published_at == first_date


def test_only_published_items_with_a_past_date_are_public():
    public = ArticleFactory()
    ArticleFactory(status=Article.Status.DRAFT)
    future = ArticleFactory(published_at=timezone.now() + timedelta(days=1))
    assert list(Article.objects.published()) == [public]
    assert not future.is_published


def test_saving_fills_the_calculated_fields_of_each_language():
    article = ArticleFactory(
        body_md_fa="## تیتر\n\nمتن فارسی $x$", body_md_en="One\n\n```mermaid\ngraph\n```"
    )
    article = Article.objects.get(pk=article.pk)
    with translation.override("fa"):
        assert article.body_html.startswith('<h2 id="تیتر">تیتر</h2>\n<p>متن فارسی <span')
        assert article.toc == [{"id": "تیتر", "title": "تیتر", "level": 2}]
        assert (article.word_count, article.reading_time) == (3, 1)
        assert (article.has_math, article.has_mermaid) == (True, False)
    with translation.override("en"):
        assert article.body_html.startswith("<p>One</p>")
        assert (article.toc, article.word_count, article.reading_time) == ([], 1, 1)
        assert (article.has_math, article.has_mermaid) == (False, True)


@pytest.mark.parametrize(
    ("media_url", "source"),
    [
        ("/media/", "data: ;"),
        ("https://files.example.com/m/", "data: https://files.example.com/m/;"),
    ],
)
def test_page_with_a_diagram_lets_the_browser_load_only_our_files(settings, media_url, source):
    settings.MEDIA_URL = media_url
    template = "components/content_assets.html"
    page = render_to_string(template, {"has_mermaid": True})
    assert f"img-src 'self' {source}" in page
    assert "https:;" not in page
    # Only a page with a player lets the browser play audio of other sites, and nothing else.
    with_audio = render_to_string(template, {"has_mermaid": True, "audio": True})
    own_media = "" if media_url.startswith("/") else media_url
    assert f"media-src 'self' {own_media} https:;" in with_audio
    assert with_audio.replace(" https:;", ";") == page
    assert "Content-Security-Policy" not in render_to_string(template, {"has_math": True})


def test_calculated_fields_of_an_empty_text_are_empty():
    article = ArticleFactory(body_md_en="English text")
    article.body_md_en = ""
    article.save()
    article = Article.objects.get(pk=article.pk)
    with translation.override("en"):
        assert (article.body_html, article.toc) == ("", [])
        assert (article.word_count, article.reading_time) == (None, None)
        assert not article.has_math


def test_saving_only_some_fields_keeps_the_text_and_its_html_together():
    article = ArticleFactory(body_md_fa="یک")
    article.body_md_fa = "یک دو"
    article.save(update_fields=["status"])
    assert Article.objects.get(pk=article.pk).body_html_fa == "<p>یک</p>\n"

    article.save(update_fields=["body_md_fa"])
    article = Article.objects.get(pk=article.pk)
    assert (article.body_html_fa, article.word_count_fa) == ("<p>یک دو</p>\n", 2)


def test_empty_english_fields_never_show_the_persian_text():
    article = ArticleFactory(
        translated=True,
        title_en="Title",
        summary_fa="خلاصه",
        seo_title_fa="سئو",
        seo_description_fa="توضیح",
    )
    article = Article.objects.get(pk=article.pk)
    with translation.override("en"):
        assert article.summary == ""
        assert article.page_title == "Title"
        assert article.meta_description == ""

        article.summary_en = "Summary"
        assert article.meta_description == "Summary"
        article.seo_title_en, article.seo_description_en = "SEO title", "SEO description"
        assert article.page_title == "SEO title"
        assert article.meta_description == "SEO description"
    with translation.override("fa"):
        assert (article.page_title, article.meta_description) == ("سئو", "توضیح")


@pytest.fixture
def fateme(client):
    user = get_user_model().objects.create_superuser("fateme", password="test")  # noqa: S106
    client.force_login(user)
    return client


ADD_URL = "/admin/testapp/article/add/"


def form_data(**changes):
    return {"title_fa": "نحو", "title_en": "Syntax", "slug": "syntax", "status": "draft", **changes}


def test_admin_form_shows_persian_labels_and_hides_calculated_fields(fateme):
    page = fateme.get(ADD_URL).content.decode()
    assert fa("show in the English section") in page
    assert 'name="title_fa"' in page
    for name in ["body_html_fa", "toc_en", "word_count_fa", "reading_time_en"]:
        assert f'name="{name}"' not in page


def test_admin_numbers_a_repeated_automatic_slug(fateme):
    for _ in range(2):
        assert fateme.post(ADD_URL, form_data()).status_code == 302
    assert set(Article.objects.values_list("slug", flat=True)) == {"syntax", "syntax-2"}


def test_admin_refuses_a_repeated_hand_written_slug(fateme):
    ArticleFactory(slug="my-address")
    response = fateme.post(ADD_URL, form_data(slug="my-address"))
    assert "slug" in response.context["adminform"].form.errors


@pytest.mark.parametrize(
    ("changes", "field"),
    [({"title_en": "", "slug": ""}, "title_en"), ({"show_in_english": "on"}, "show_in_english")],
)
def test_admin_shows_the_error_next_to_the_field(fateme, changes, field):
    response = fateme.post(ADD_URL, form_data(**changes))
    assert set(response.context["adminform"].form.errors) == {field}
    assert not Article.objects.exists()


@pytest.mark.parametrize(
    ("status", "slug", "warned"),
    [("published", "new", True), ("published", "old", False), ("draft", "new", False)],
)
def test_admin_warns_when_a_published_address_changes(fateme, status, slug, warned):
    article = ArticleFactory(slug="old", status=status)
    url = reverse("admin:testapp_article_change", args=[article.pk])
    data = form_data(
        slug=slug, status=status, published_at_0="2026-12-09", published_at_1="12:00:00"
    )
    page = fateme.post(url, data, follow=True).content.decode()
    warning = fa("The address of a published item changed. Old links to it no longer work.")
    assert (warning in page) is warned
    article.refresh_from_db()
    assert article.slug == slug


@pytest.mark.parametrize("language", ["fa", "en"])
def test_scroll_boxes_have_a_name_in_the_language_of_the_page(language):
    with translation.override(language):
        page = render_to_string("components/content_assets.html", {})
    for key, name in [
        ("table", "Table, can be scrolled"),
        ("code", "Code, can be scrolled"),
        ("formula", "Formula, can be scrolled"),
        ("diagram", "Diagram, can be scrolled"),
    ]:
        assert f'data-{key}="{fa(name) if language == "fa" else name}"' in page
