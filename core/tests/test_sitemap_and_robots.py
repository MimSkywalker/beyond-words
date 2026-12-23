import re
from xml.etree import ElementTree

import pytest

from core.models import SiteSettings
from core.sitemaps import SITEMAPS, ContentSitemap
from tests.testapp.factories import ArticleFactory
from tests.testapp.models import Article

pytestmark = pytest.mark.django_db

NAMESPACES = {
    "s": "http://www.sitemaps.org/schemas/sitemap/0.9",
    "x": "http://www.w3.org/1999/xhtml",
}


def read_sitemap(client):
    """Return {path: {language: path}} for every address in the sitemap."""
    response = client.get("/sitemap.xml")
    assert response.status_code == 200
    root = ElementTree.fromstring(response.content)  # noqa: S314
    result = {}
    for url in root.findall("s:url", NAMESPACES):
        links = url.findall("x:link", NAMESPACES)
        result[url.find("s:loc", NAMESPACES).text.removeprefix("http://testserver")] = {
            link.get("hreflang"): link.get("href").removeprefix("http://testserver")
            for link in links
        }
    return result


def test_sitemap_has_the_homepage_and_only_the_enabled_sections(client):
    home = {"fa": "/fa/", "en": "/en/"}
    assert read_sitemap(client) == {"/fa/": home, "/en/": home}

    SiteSettings(show_resume=True).save()
    assert set(read_sitemap(client)) == {"/fa/", "/en/", "/fa/resume/", "/en/resume/"}


@pytest.mark.urls("tests.testapp.root_urls")
def test_content_is_listed_only_in_the_languages_it_exists_in(client, monkeypatch):
    class ArticleSitemap(ContentSitemap):
        model = Article
        section_key = "journal"

    monkeypatch.setitem(SITEMAPS, "articles", ArticleSitemap)
    ArticleFactory(slug="persian")
    ArticleFactory(slug="both", translated=True)
    ArticleFactory(slug="draft", status=Article.Status.DRAFT)
    assert not any("/articles/" in path for path in read_sitemap(client))

    SiteSettings(show_journal=True).save()
    both = {"fa": "/fa/articles/both/", "en": "/en/articles/both/"}
    articles = {path: links for path, links in read_sitemap(client).items() if "articles" in path}
    assert articles == {
        "/fa/articles/persian/": {"fa": "/fa/articles/persian/"},
        "/fa/articles/both/": both,
        "/en/articles/both/": both,
    }


def test_robots_file_hides_the_admin_and_points_to_the_sitemap(client):
    response = client.get("/robots.txt")
    assert response.headers["Content-Type"].startswith("text/plain")
    lines = response.content.decode().splitlines()
    assert "Disallow: /admin/" in lines
    assert "Sitemap: http://testserver/sitemap.xml" in lines
    assert not re.search(r"Disallow: /$", response.content.decode(), re.MULTILINE)
