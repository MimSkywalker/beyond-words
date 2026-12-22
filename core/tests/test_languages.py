import pytest
from django.conf import settings
from django.urls import reverse

ENGLISH_BROWSER = {"Accept-Language": "en-US,en;q=0.9"}


@pytest.fixture
def english_client(client):
    """A visitor whose browser and language cookie both ask for English."""
    client.cookies[settings.LANGUAGE_COOKIE_NAME] = "en"
    return client


def test_root_always_redirects_to_persian(english_client):
    response = english_client.get("/", headers=ENGLISH_BROWSER)
    assert response.status_code == 302
    assert response.url == "/fa/"


@pytest.mark.django_db
@pytest.mark.parametrize(("language", "direction"), [("fa", "rtl"), ("en", "ltr")])
def test_the_url_decides_the_language(english_client, language, direction):
    response = english_client.get(f"/{language}/", headers=ENGLISH_BROWSER)
    assert response.status_code == 200
    assert f'<html lang="{language}" dir="{direction}">' in response.content.decode()
    assert response.headers["Content-Language"] == language


@pytest.mark.django_db
def test_admin_is_always_persian(english_client):
    response = english_client.get(reverse("admin:login"), headers=ENGLISH_BROWSER)
    assert response.request["PATH_INFO"] == "/admin/login/"
    assert 'lang="fa" dir="rtl"' in response.content.decode()


@pytest.mark.django_db
def test_unknown_language_prefix_is_not_found(client):
    assert client.get("/de/").status_code == 404
