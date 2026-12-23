import re

import pytest
from django.db import OperationalError

from core.models import SiteSettings
from tests.utils import fa

PALETTE = {"#bec5ca", "#f6d9c8", "#f0803c", "#f8f7f4", "#444441", "#ffffff", "#e4e5e2"}


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("path", "language", "switch"),
    [("/fa/unknown/", "fa", "/en/"), ("/en/unknown/", "en", "/fa/"), ("/unknown/", "fa", "/en/")],
)
def test_not_found_page(client, path, language, switch):
    SiteSettings(show_resume=True).save()
    response = client.get(path, headers={"Accept-Language": "en"})
    page = response.content.decode()
    message = "This page was <em>not found</em>."

    assert response.status_code == 404
    assert f'<html lang="{language}"' in page
    assert (fa(message) if language == "fa" else message) in page
    assert f'<a href="/{language}/resume/"' in page  # The menu is still there.
    assert f'<a href="{switch}" lang=' in page
    assert 'rel="alternate"' not in page


@pytest.mark.django_db
def test_page_of_a_disabled_section_does_not_link_to_itself(client):
    page = client.get("/en/resume/").content.decode()
    assert "/resume/" not in page
    assert 'rel="alternate"' not in page


@pytest.mark.django_db
@pytest.mark.parametrize("language", ["fa", "en"])
@pytest.mark.parametrize("show_school", [True, False])
def test_not_found_page_offers_the_lessons_only_when_they_are_on(client, language, show_school):
    SiteSettings(show_school=show_school).save()
    page = client.get(f"/{language}/unknown/").content.decode()
    main = page[page.index("<main") : page.index("</main>")]

    def shown(text):
        return (fa(text) if language == "fa" else text) in main

    assert f'<a href="/{language}/" class="button button-primary">' in main
    assert (f'<a href="/{language}/school/"' in main) is show_school
    assert shown("Continue from the homepage, or see the lessons.") is show_school
    assert shown("Continue from the homepage.") is not show_school
    assert ("\u06f4\u06f0\u06f4" if language == "fa" else "404") in main


@pytest.mark.parametrize("language", ["fa", "en"])
def test_error_page_works_without_the_database(client, monkeypatch, caplog, language):
    details = 'connection to server at "10.0.0.5" failed for user "secret_user"'

    def fail():
        raise OperationalError(details)

    monkeypatch.setattr(SiteSettings, "load", fail)
    client.raise_request_exception = False
    response = client.get(f"/{language}/")
    page = response.content.decode()
    message = "Something went wrong"

    assert response.status_code == 500
    assert f'<html lang="{language}"' in page
    assert (fa(message) if language == "fa" else message) in page
    # Nothing is loaded from anywhere, and the only link goes to the homepage.
    for piece in ["/static/", "<link", "<script", "<img", "url(", "@import", "src="]:
        assert piece not in page, piece
    assert re.findall(r'href="([^"]*)"', page) == [f"/{language}/"]
    assert set(re.findall(r"#[0-9a-f]{6}\b", page)) <= PALETTE
    assert ":focus-visible { outline: 2px solid #444441" in page
    for secret in ["10.0.0.5", "secret_user", "OperationalError", "Traceback"]:
        assert secret not in page
    # The reason must still reach the log, or nobody could fix the problem.
    assert details in caplog.text
