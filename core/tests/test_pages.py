import re

import pytest
from django.urls import reverse
from django.utils import translation

from core.models import SiteSettings
from tests.utils import fa

pytestmark = pytest.mark.django_db

FLAGS = {
    "resume": "show_resume",
    "publications": "show_publications",
    "school": "show_school",
    "journal": "show_journal",
    "contact": "show_contact",
}
LABELS = ["Home", "Résumé", "Publications", "Linguistics School", "Journal", "Contact"]
URLS = ["", "resume/", "publications/", "school/", "journal/", "contact/"]


@pytest.fixture
def all_sections():
    SiteSettings(**dict.fromkeys(FLAGS.values(), True)).save()


def get_menus(response):
    """Return the (url, label) links of the header menu and of the footer menu."""
    page = response.content.decode()
    menus = re.findall(r"<nav.*?</nav>", page, re.DOTALL)
    assert len(menus) == 2
    return [re.findall(r'<a href="([^"]+)"[^>]*>([^<]+)</a>', menu) for menu in menus]


@pytest.mark.parametrize("language", ["fa", "en"])
def test_only_home_is_in_the_menus_when_every_flag_is_off(client, language):
    header, footer = get_menus(client.get(f"/{language}/"))
    label = fa("Home") if language == "fa" else "Home"
    assert header == footer == [(f"/{language}/", label)]


@pytest.mark.parametrize("language", ["fa", "en"])
def test_six_links_in_order_when_every_flag_is_on(client, all_sections, language):
    header, footer = get_menus(client.get(f"/{language}/"))
    labels = [fa(label) for label in LABELS] if language == "fa" else LABELS
    urls = [f"/{language}/{url}" for url in URLS]
    assert header == footer == list(zip(urls, labels, strict=True))


@pytest.mark.parametrize("language", ["fa", "en"])
@pytest.mark.parametrize("section", FLAGS)
def test_section_page_follows_its_own_flag(client, section, language):
    others = {flag: True for key, flag in FLAGS.items() if key != section}
    SiteSettings(**others).save()
    url = f"/{language}/{section}/"
    assert client.get(url).status_code == 404

    SiteSettings(**{FLAGS[section]: True}).save()
    response = client.get(url)
    assert response.status_code == 200
    assert f'<a href="{url}" aria-current="page">' in response.content.decode()
    with translation.override(language):
        assert reverse(f"{section}:index") == url


@pytest.mark.parametrize(("path", "other"), [("", "en"), ("resume/", "en"), ("", "fa")])
def test_page_links_to_itself_in_the_other_language(client, all_sections, path, other):
    current = "fa" if other == "en" else "en"
    page = client.get(f"/{current}/{path}").content.decode()
    assert re.search(rf'<a href="/{other}/{path}"[^>]*data-language-switch>', page)
    assert re.findall(r'<link rel="alternate" hreflang="(\w+)" href="([^"]+)">', page) == [
        ("fa", f"http://testserver/fa/{path}"),
        ("en", f"http://testserver/en/{path}"),
    ]


def test_contact_details_are_shown_but_social_links_are_not(client):
    SiteSettings(
        email="fateme@example.com",
        phone="+98 000",
        telegram_url="https://example.com/telegram",
        footer_text_en="Language",
    ).save()
    page = client.get("/en/").content.decode()
    assert "mailto:fateme@example.com" in page
    assert "+98 000" in page
    assert "Language</p>" in page
    assert "https://example.com/telegram" not in page
