import logging

import pytest
from django.db import OperationalError, connection
from django.urls import reverse

from tests.utils import fa

CONNECTED = fa("The database is connected.")
NOT_CONNECTED = fa("The database is not connected. Please try again in a few minutes.")


@pytest.mark.django_db
def test_hello_page_when_the_database_is_connected(client):
    response = client.get("/fa/")
    page = response.content.decode()

    assert reverse("core:hello") == "/fa/"
    assert response.status_code == 200
    assert '<html lang="fa" dir="rtl">' in page
    assert fa("Hello") in page
    assert "/static/css/site.css" in page
    assert CONNECTED in page
    assert NOT_CONNECTED not in page


@pytest.mark.parametrize("debug", [False, True])
def test_hello_page_when_the_database_is_down(client, settings, monkeypatch, caplog, debug):
    settings.DEBUG = debug
    details = 'connection to server at "10.0.0.5", port 5999 failed for user "secret_user"'

    def fail():
        raise OperationalError(details)

    monkeypatch.setattr(connection, "cursor", fail)
    with caplog.at_level(logging.ERROR, logger="core.views"):
        response = client.get("/fa/")
    page = response.content.decode()

    assert response.status_code == 503
    assert NOT_CONNECTED in page
    assert CONNECTED not in page
    for secret in ["10.0.0.5", "5999", "secret_user", "OperationalError", "Traceback"]:
        assert secret not in page
    # The reason must still reach the log, or nobody could fix the problem.
    assert details in caplog.text
