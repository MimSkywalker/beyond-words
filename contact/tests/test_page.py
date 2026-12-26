"""The contact page: services, form, contact details, and its place in the site."""

import re
from html import unescape

import pytest

from contact.models import ContactMessage, Service
from core.models import SiteSettings
from core.tests.test_sitemap_and_robots import read_sitemap
from tests.utils import fa

from .factories import ServiceFactory
from .utils import migration, restore_default_services

pytestmark = pytest.mark.django_db

PERSIAN = re.compile(r"[\u0600-\u06FF]")
LANGUAGES = ["fa", "en"]


@pytest.fixture(autouse=True)
def contact_page(db):
    Service.objects.all().delete()
    SiteSettings(show_contact=True).save()


def get_main(response):
    return unescape(re.search(r"<main.*</main>", response.content.decode(), re.DOTALL)[0])


def get_options(page):
    return [text.strip() for text in re.findall(r"<option[^>]*>([^<]*)</option>", page)]


def get_cards(page):
    return re.findall(r"<h3[^>]*>([^<]*)</h3>", page)


def text(message, language):
    return fa(message) if language == "fa" else message


# Services


@pytest.mark.parametrize("language", LANGUAGES)
def test_nine_services_are_cards_and_subjects_in_order(client, language):
    restore_default_services()
    page = get_main(client.get(f"/{language}/contact/"))
    column = 1 if language == "fa" else 2
    titles = [service[column] for service in migration.SERVICES]
    assert get_cards(page) == titles
    ends = [text("Please select", language), text("Other subject", language)]
    assert get_options(page) == [ends[0], *titles, ends[1]]
    for service in migration.SERVICES:
        assert service[column + 2] in page


def test_services_follow_the_changes_in_the_panel(client):
    first, second, third = ServiceFactory.create_batch(3)
    first.title_en, first.order = "Renamed", 10
    first.save()
    second.delete()
    page = get_main(client.get("/en/contact/"))
    assert get_cards(page) == ["Sample Service", "Renamed"]
    assert get_options(page) == ["Please select", "Sample Service", "Renamed", "Other subject"]


def test_service_without_english_is_not_on_the_english_page(client):
    ServiceFactory(title_en="")
    ServiceFactory(title_en="Only a title", description_en="")
    page = get_main(client.get("/en/contact/"))
    assert get_cards(page) == ["Only a title"]
    assert get_options(page) == ["Please select", "Only a title", "Other subject"]
    assert not PERSIAN.search(page)
    assert len(get_cards(get_main(client.get("/fa/contact/")))) == 2


@pytest.mark.parametrize("language", LANGUAGES)
def test_without_services_there_is_no_section_and_the_form_works(client, language):
    url = f"/{language}/contact/"
    page = get_main(client.get(url))
    assert 'data-section="services"' not in page
    assert 'data-section="message"' in page
    assert get_options(page) == [
        text("Please select", language),
        text("Other subject", language),
    ]
    data = {"name": "a", "email": "a@example.com", "subject": "other", "body": "b"}
    assert client.post(url, data).status_code == 302
    assert ContactMessage.objects.count() == 1


def test_text_of_a_service_is_escaped(client):
    ServiceFactory(title_en="<script>1</script>")
    response = client.get("/en/contact/")
    assert "<script>1" not in response.content.decode()


# Contact details


@pytest.mark.parametrize("language", LANGUAGES)
@pytest.mark.parametrize(
    ("email", "phone"),
    [
        ("a@example.com", "+98 000 000 0000"),
        ("a@example.com", ""),
        ("", "+98 000 000 0000"),
        ("", ""),
        ("", "-"),
    ],
)
def test_only_filled_in_details_are_shown(client, language, email, phone):
    SiteSettings(show_contact=True, email=email, phone=phone).save()
    page = get_main(client.get(f"/{language}/contact/"))
    has_phone = phone not in ("", "-")
    assert ("mailto:" in page) == bool(email)
    assert ("tel:" in page) == has_phone
    assert ('data-section="details"' in page) == (bool(email) or has_phone)
    assert (f"</svg> {text('Email', language)}</dt>" in page) == bool(email)
    assert (f"</svg> {text('Phone', language)}</dt>" in page) == has_phone


@pytest.mark.parametrize(
    ("language", "shown"), [("fa", "+۹۸ ۰۰۰ ۰۰۰ ۰۰۰۰"), ("en", "+98 000 000 0000")]
)
def test_details_are_left_to_right_and_the_link_has_latin_digits(client, language, shown):
    SiteSettings(show_contact=True, email="a@example.com", phone="+98 000 000 0000").save()
    page = get_main(client.get(f"/{language}/contact/"))
    assert f'<a href="tel:+980000000000" dir="ltr">{shown}</a>' in page
    assert '<a href="mailto:a@example.com" dir="ltr">a@example.com</a>' in page


# The place of the page in the site


@pytest.mark.parametrize("language", LANGUAGES)
def test_page_is_everywhere_when_it_is_on(client, language):
    url = f"/{language}/contact/"
    both = {"fa": "/fa/contact/", "en": "/en/contact/"}
    home = client.get(f"/{language}/").content.decode()
    menus = re.findall(r"<nav.*?</nav>", home, re.DOTALL)
    assert [f'href="{url}"' in menu for menu in menus] == [True, True]
    assert read_sitemap(client)[url] == both

    for address in [url, f"{url}?sent=1"]:
        page = client.get(address).content.decode()
        links = re.findall(r'<link rel="alternate" hreflang="(\w+)" href="([^"]+)">', page)
        assert links == [(code, f"http://testserver{path}") for code, path in both.items()]


@pytest.mark.parametrize("language", LANGUAGES)
def test_page_is_nowhere_when_it_is_off(client, language):
    SiteSettings(show_resume=True).save()
    url = f"/{language}/contact/"
    assert "/contact/" not in client.get(f"/{language}/").content.decode()
    assert not any("/contact/" in path for path in read_sitemap(client))
    assert client.get(url).status_code == 404
    data = {"name": "a", "email": "a@example.com", "subject": "other", "body": "b"}
    for sent in [data, data | {"more_info": "x"}, {}]:
        assert client.post(url, sent).status_code == 404
    assert not ContactMessage.objects.exists()


def test_english_page_has_no_persian_text(client):
    restore_default_services()
    for address in ["", "?sent=1"]:
        page = get_main(client.get(f"/en/contact/{address}"))
        assert not PERSIAN.search(page)
        assert ('role="status"' in page) == bool(address)
