import json

import pytest
from django.contrib.auth import get_user_model
from django.test import Client
from django.urls import reverse

from core.models import SiteSettings
from tests.testapp.factories import ArticleFactory
from tests.utils import fa

pytestmark = [pytest.mark.django_db, pytest.mark.urls("tests.testapp.root_urls")]

URL = "/admin/markdown-preview/"


@pytest.fixture(autouse=True)
def journal_is_on():
    SiteSettings(show_journal=True).save()


@pytest.fixture
def fateme(client):
    user = get_user_model().objects.create_superuser("fateme", password="test")  # noqa: S106
    client.force_login(user)
    return client


def preview(client, text, language="fa", **data):
    response = client.post(URL, {"text": text, "language": language, **data})
    assert response.status_code == 200
    return response.json()


def test_preview_is_the_same_html_that_saving_makes(fateme):
    ArticleFactory(slug="target", title_fa="نحو", title_en="Syntax", translated=True)
    text = "## A\n\n[[Syntax]] ==b== /tʰ/ $x$ [^1]\n\n[^1]: note\n\n> [!tip]\n> c"
    article = ArticleFactory(body_md_fa=text, body_md_en=text)
    for language in ["fa", "en"]:
        page = preview(fateme, text, language)["page"]
        assert getattr(article, f"body_html_{language}") in page
        assert f'<html lang="{language}" dir="{"rtl" if language == "fa" else "ltr"}">' in page


def test_preview_loads_only_the_scripts_that_the_text_needs(fateme):
    page = preview(fateme, "text")["page"]
    assert "katex" not in page
    assert "mermaid" not in page
    assert "katex.min.js" in preview(fateme, "$x$")["page"]
    page = preview(fateme, "```mermaid\npie\n```")["page"]
    assert "content-mermaid.js" in page
    # The same safety rule as on the site.
    assert "Content-Security-Policy" in page


def test_preview_is_safe(fateme):
    page = preview(fateme, "<script>alert(1)</script><img src=x onerror=alert(1)>")["page"]
    assert "alert(1)</script>" not in page
    assert "onerror" not in page


def test_warnings_are_in_persian_for_both_languages(fateme):
    for language in ["fa", "en"]:
        warnings = preview(fateme, "![[lost.png]]", language)["warnings"]
        assert len(warnings) == 1
        assert "lost.png" in warnings[0]
        assert any("\u0600" <= letter <= "\u06ff" for letter in warnings[0])


def test_preview_knows_which_item_is_being_edited(fateme):
    article = ArticleFactory(title_fa="نحو", title_en="Syntax")
    link = f'href="/fa/articles/{article.slug}/"'
    assert link in preview(fateme, "[[نحو]]")["page"]
    # Like the saved text: an item never links to itself.
    assert link not in preview(fateme, "[[نحو]]", item=f"testapp.article:{article.pk}")["page"]


@pytest.mark.parametrize(
    "item", ["x", "testapp.article:x", "testapp.article:0", "a.b:1", "auth.user:1"]
)
def test_unknown_item_is_ignored(fateme, item):
    assert "<p>text</p>" in preview(fateme, "text", item=item)["page"]


def test_preview_is_only_for_staff(client):
    data = {"text": "text", "language": "fa"}
    assert client.post(URL, data).status_code == 403
    visitor = get_user_model().objects.create_user("visitor")
    client.force_login(visitor)
    assert client.post(URL, data).status_code == 403


def test_preview_refuses_wrong_requests(fateme):
    assert fateme.get(URL).status_code == 405
    assert fateme.post(URL, {"text": "text", "language": "de"}).status_code == 400
    strict = Client(enforce_csrf_checks=True)
    strict.force_login(get_user_model().objects.get())
    assert strict.post(URL, {"text": "text", "language": "fa"}).status_code == 403


def test_form_has_an_editor_for_the_text_of_each_language(fateme):
    article = ArticleFactory()
    add_url = reverse("admin:testapp_article_add")
    change_url = reverse("admin:testapp_article_change", args=[article.pk])
    for url, item in [(add_url, ""), (change_url, f"testapp.article:{article.pk}")]:
        response = fateme.get(url)
        fields = response.context["adminform"].form.fields
        editors = {
            name: field.widget.language
            for name, field in fields.items()
            if hasattr(field.widget, "language")
        }
        assert editors == {"body_md_fa": "fa", "body_md_en": "en"}
        html = response.content.decode()
        assert html.count(f'data-item="{item}"') == 2
        assert html.count("easymde.min.js") == 1


def test_editor_labels_are_persian():
    from django.utils import translation

    from core.editor import MarkdownEditorWidget

    with translation.override("fa"):
        attrs = MarkdownEditorWidget("fa").get_context("text", "", None)["widget"]["attrs"]
    labels = json.loads(attrs["data-labels"])
    assert labels["bold"] == fa("Bold") != "Bold"
    assert all(any("\u0600" <= letter <= "\u06ff" for letter in label) for label in labels.values())
