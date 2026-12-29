import pytest
from django.contrib.auth import get_user_model
from django.core.management import call_command

from core.styleguide import PALETTE, read_sample
from tests.utils import fa

pytestmark = pytest.mark.django_db

URLS = {"fa": "/fa/dev/styleguide/", "en": "/en/dev/styleguide/"}


@pytest.fixture
def demo_images(settings):
    settings.DEBUG = True
    call_command("seed_demo", "--only=core", verbosity=0)


@pytest.mark.parametrize("language", ["fa", "en"])
def test_sample_shows_every_feature_without_warnings(client, demo_images, language):
    response = client.get(URLS[language])
    assert response.context["result"].warnings == []
    assert len(response.context["result"].toc) == 5
    html = response.content.decode()
    for piece in [
        f'<html lang="{language}"',
        "<strong>",
        "<em>",
        "<s>",
        "<mark>",
        "<code>",
        "<br",
        '<span class="ipa"',
        '<span class="tag"',
        'class="footnotes"',
        "<table>",
        "<figure",
        'width="420"',
        "<ol>",
        'type="checkbox"',
        "<blockquote>",
        '<pre class="mermaid"',
        'class="math-inline"',
        'class="math-block"',
        "callout-note",
        "callout-example",
        "callout-warning",
        "<details",
        "<hr",
        'href="https://example.com"',
        'content="noindex"',
        "data-level=",
        'class="quote-source"',
        "\u2066",
    ]:
        assert piece in html, piece
    # Hidden parts, and signs that must never reach the visitor.
    for piece in ["%%", "[[", "note: this part", "<h5>"]:
        assert piece not in html, piece


@pytest.mark.parametrize("language", ["fa", "en"])
def test_page_shows_every_shared_component(client, demo_images, settings, language):
    html = client.get(URLS[language]).content.decode()
    components = html[html.index("data-components") : html.index("data-counts")]
    styles = (settings.BASE_DIR / "static/css/site.css").read_text()
    for name in PALETTE:
        assert f"bg-{name}" in components
        assert f".bg-{name}{{" in styles
    for piece in ["section-title-large", "button-primary", "button-outline", 'class="label"']:
        assert piece in components, piece
    assert components.count('<article class="card') == 3
    assert components.count("<img") == 2
    for piece in ["data-faq", "data-toc", "data-share-box", "data-author", "?page=2", "<dl"]:
        assert piece in components, piece


def test_cards_need_no_demo_images(client):
    html = client.get(URLS["fa"]).content.decode()
    assert html.count('<article class="card') == 3


def test_image_without_english_texts_shows_no_persian_caption(client, demo_images):
    assert "شکل موج" in client.get(URLS["fa"]).content.decode()
    assert "شکل موج" not in client.get(URLS["en"]).content.decode()


def test_missing_demo_images_give_warnings_and_no_error(client):
    assert len(client.get(URLS["fa"]).context["result"].warnings) == 3


def test_editors_are_only_for_staff(client):
    response = client.get(URLS["fa"])
    html = response.content.decode()
    assert "data-markdown-editor" not in html
    assert "easymde" not in html
    assert f'href="/admin/login/?next={URLS["fa"]}"' in html

    client.force_login(get_user_model().objects.create_user("visitor"))
    assert "data-markdown-editor" not in client.get(URLS["fa"]).content.decode()

    client.force_login(get_user_model().objects.create_user("fateme", is_staff=True))
    html = client.get(URLS["fa"]).content.decode()
    assert fa("Editors with live preview") in html
    for language in ["fa", "en"]:
        assert f'data-markdown-editor="{language}"' in html
        assert read_sample(language).splitlines()[4][:40].replace("'", "&#x27;") in html


def test_styleguide_is_not_in_the_sitemap(client):
    assert "styleguide" not in client.get("/sitemap.xml").content.decode()
