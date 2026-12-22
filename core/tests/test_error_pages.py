import pytest
from django.db import OperationalError

from core.models import SiteSettings
from tests.utils import fa


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("path", "language", "switch"),
    [("/fa/unknown/", "fa", "/en/"), ("/en/unknown/", "en", "/fa/"), ("/unknown/", "fa", "/en/")],
)
def test_not_found_page(client, path, language, switch):
    SiteSettings(show_resume=True).save()
    response = client.get(path, headers={"Accept-Language": "en"})
    page = response.content.decode()
    message = "This page was not found."

    assert response.status_code == 404
    assert f'<html lang="{language}"' in page
    assert (fa(message) if language == "fa" else message) in page
    assert f'<a href="/{language}/resume/">' in page  # The menu is still there.
    assert f'<a href="{switch}" lang=' in page
    assert 'rel="alternate"' not in page


@pytest.mark.django_db
def test_page_of_a_disabled_section_does_not_link_to_itself(client):
    page = client.get("/en/resume/").content.decode()
    assert "/resume/" not in page
    assert 'rel="alternate"' not in page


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
    assert "/static/" not in page
    for secret in ["10.0.0.5", "secret_user", "OperationalError", "Traceback"]:
        assert secret not in page
    # The reason must still reach the log, or nobody could fix the problem.
    assert details in caplog.text
