import pytest
from playwright.sync_api import expect

from tests.utils import fa

pytestmark = pytest.mark.e2e

URL = "https://audio.example.com/1.mp3"


def test_button_fills_in_the_size_and_the_duration(admin_page, live_server):
    page = admin_page
    page.goto(f"{live_server.url}/admin/school/episode/add/", wait_until="networkidle")
    button = page.locator("[data-read-audio]")
    status = page.locator(".audio-reader [role=status]")

    # The server refuses this link itself, and nothing is filled in.
    page.fill("[name=audio_url]", "ftp://audio.example.com/1.mp3")
    button.click()
    expect(status).to_contain_text(
        fa("This link cannot be used. It must start with https:// or http://.")
    )
    expect(page.locator("[name=file_size]")).to_have_value("")

    sent = []

    def answer(route):
        sent.append(route.request.post_data)
        route.fulfill(json={"message": "ok", "file_size": 1234, "duration": "0:24:10"})

    page.route("**/read-audio/", answer)
    page.fill("[name=audio_url]", URL)
    button.click()
    expect(status).to_have_text("ok")
    expect(page.locator("[name=file_size]")).to_have_value("1234")
    expect(page.locator("[name=duration]")).to_have_value("0:24:10")
    assert "url=https%3A%2F%2Faudio.example.com%2F1.mp3" in sent[0]

    # Such as the login page after a logout.
    page.route("**/read-audio/", lambda route: route.fulfill(body="<html>"))
    page.fill("[name=file_size]", "99")
    button.click()
    expect(status).to_have_text(button.get_attribute("data-failed"))
    expect(page.locator("[name=file_size]")).to_have_value("99")
    expect(button).to_be_enabled()
