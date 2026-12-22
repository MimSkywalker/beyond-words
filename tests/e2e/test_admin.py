import re

import pytest
from django.conf import settings
from django.contrib.auth import get_user_model
from playwright.sync_api import expect

from core.models import SiteSettings
from tests.testapp.factories import ArticleFactory
from tests.testapp.models import Article
from tests.utils import fa

pytestmark = [pytest.mark.e2e, pytest.mark.urls("tests.testapp.root_urls")]

PASSWORD = "test-password"  # noqa: S105


@pytest.fixture
def fateme(db):
    return get_user_model().objects.create_superuser("fateme", password=PASSWORD)


@pytest.fixture
def admin_page(watched_page, live_server, client, fateme):
    """A page that is logged in, and fails on any outside request."""
    client.force_login(fateme)
    name = settings.SESSION_COOKIE_NAME
    cookie = {"name": name, "value": client.cookies[name].value, "url": live_server.url}
    watched_page.context.add_cookies([cookie])
    return watched_page


def test_login_and_start_page(watched_page, live_server, fateme, width, assert_no_green):
    page = watched_page
    page.goto(f"{live_server.url}/admin/", wait_until="networkidle")
    assert_no_green(page)
    page.locator("[name=username]").fill("fateme")
    page.locator("[name=password]").fill(PASSWORD)
    page.locator("[type=submit]").click()
    expect(page).to_have_title(re.compile(fa("Fateme Ebrahimipur")))
    page.wait_for_load_state("networkidle")

    expect(page.locator("html")).to_have_attribute("dir", "rtl")
    fonts = page.evaluate(
        "[...document.fonts].filter(f => f.status === 'loaded').map(f => f.family)"
    )
    families = {family.strip('"') for family in fonts}
    assert "Shabnam" in families
    assert "Inter" not in families
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert_no_green(page)


def test_editing_an_item(admin_page, live_server, width, assert_no_green):
    page = admin_page
    article = ArticleFactory(show_in_english=True, translated=True)
    page.goto(f"{live_server.url}/admin/testapp/article/{article.pk}/change/")
    page.wait_for_load_state("networkidle")
    # A switch that is on, and a delete button, are green and red in Unfold itself.
    expect(page.locator("[name=show_in_english]")).to_have_css(
        "background-color", "rgb(240, 128, 60)"
    )
    assert_no_green(page)

    # An error in a closed tab opens that tab.
    title = page.locator("[name=title_fa]")
    expect(title).to_be_hidden()
    page.locator("nav > a", has_text=re.compile(fa("Persian"))).click()
    title.fill("")
    page.locator("[name=_save]").click()
    page.wait_for_load_state("networkidle")
    expect(title).to_be_visible()
    expect(page.locator(".errornote")).to_have_css("background-color", "rgb(246, 217, 200)")
    assert_no_green(page)

    title.fill("عنوان تازه")
    page.locator("[name=_save]").click()
    page.wait_for_load_state("networkidle")
    expect(page).to_have_url(f"{live_server.url}/admin/testapp/article/")
    # The success message: a tint of the palette gray, not green.
    message = page.locator(".bg-green-100", has_text="عنوان تازه")
    expect(message).to_have_css("background-color", "rgb(229, 232, 234)")
    assert_no_green(page)
    article.refresh_from_db()
    assert article.title_fa == "عنوان تازه"


def test_address_is_made_while_typing_the_english_title(admin_page, live_server):
    page = admin_page
    page.goto(f"{live_server.url}/admin/testapp/article/add/", wait_until="networkidle")
    page.locator("nav > a", has_text=re.compile(fa("English"))).click()
    page.locator("[name=title_en]").press_sequentially("What is Syntax")
    expect(page.locator("[name=slug]")).to_have_value("what-is-syntax")
    page.wait_for_load_state("networkidle")


def test_button_updates_all_texts(admin_page, live_server, assert_no_green):
    page = admin_page
    article = ArticleFactory(body_md_fa="متن")
    Article.objects.filter(pk=article.pk).update(body_html_fa="old")
    page.goto(f"{live_server.url}/admin/testapp/article/", wait_until="networkidle")
    page.get_by_text(fa("Update all texts")).click()
    button = page.get_by_role("button", name=fa("Update"), exact=True)
    expect(button).to_be_visible()
    assert_no_green(page)
    button.click()
    expect(page.locator(".bg-green-100")).to_contain_text("۱")
    page.wait_for_load_state("networkidle")
    article.refresh_from_db()
    assert article.body_html_fa == "<p>متن</p>\n"


def test_other_pages_use_no_green_and_no_other_site(
    admin_page, live_server, fateme, assert_no_green
):
    page = admin_page
    SiteSettings(show_journal=True).save()
    article = ArticleFactory()
    for path in [
        "core/sitesettings/1/change/",
        "core/mediaimage/",
        "core/mediaimage/add/",
        f"testapp/article/{article.pk}/delete/",
        f"testapp/article/{article.pk}/history/",
        f"auth/user/{fateme.pk}/change/",
        "password_change/",
    ]:
        page.goto(f"{live_server.url}/admin/{path}", wait_until="networkidle")
        assert_no_green(page)
