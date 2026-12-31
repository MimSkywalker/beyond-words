import gettext
import hashlib
import os
import re
import shutil
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path

import pytest
import unfold
from django.contrib import admin
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.urls import NoReverseMatch, reverse
from django.utils import translation

from config.settings.unfold import UNFOLD
from core import rerender
from core.models import MediaImage, SiteSettings
from tests.testapp.factories import ArticleFactory
from tests.testapp.models import Article
from tests.utils import fa

pytestmark = [pytest.mark.django_db, pytest.mark.urls("tests.testapp.root_urls")]

CORE_ITEMS = [
    fa(name)
    for name in [
        "site settings",
        "image library",
        "topics",
        "authors",
        "newsletter subscribers",
        "newsletters",
    ]
]
LIST_URL = "/admin/testapp/article/"
UPDATE_URL = f"{LIST_URL}update-all-texts/"
# Only a programmer can cause these, so they stay in English.
DEVELOPER_TEXTS = [
    "Dataset not found. No action performed.",
    "You can not create nested object without parent",
    'Field <strong class="font-semibold">{field_name}</strong> is not an autocomplete field. '
    "Please add it to the `autocomplete_fields` list.",
]


@pytest.fixture
def fateme(client):
    user = get_user_model().objects.create_superuser("fateme", password="test")  # noqa: S106
    client.force_login(user)
    return client


def menu(response):
    """Return the menu as the admin sees it: the titles of the groups and their items."""
    return [
        (str(group["title"] or ""), [item["title"] for item in group["items"]])
        for group in response.context["sidebar_navigation"]
    ]


def test_menu_has_the_order_of_the_site_and_no_groups(fateme):
    response = fateme.get("/admin/")
    first, *middle, last = menu(response)
    assert first == (fa("Shared settings and content"), CORE_ITEMS)
    # The test app is not a section of the site, so it comes after the sections.
    assert [title for title, _items in middle] == [
        fa("Résumé"),
        fa("Linguistics School"),
        fa("Contact"),
        "Testapp",
    ]
    assert last[0] == fa("User account")
    assert len(last[1]) == 1
    # The start page has the same order.
    names = [(app["name"], len(app["models"])) for app in response.context["app_list"]]
    assert names == [(title, len(items)) for title, items in [first, *middle, last]]
    assert not response.wsgi_request.user.groups.exists()
    with pytest.raises(NoReverseMatch):
        reverse("admin:auth_group_changelist")


def test_menu_puts_a_new_section_in_its_place(fateme, monkeypatch):
    from core import admin_menu
    from core.sections import Section

    section = Section("testapp", "Section title", "core:home")
    monkeypatch.setattr(admin_menu, "SECTIONS", [section, *admin_menu.SECTIONS])
    assert menu(fateme.get("/admin/"))[1] == ("Section title", ["Articles"])


def test_menu_marks_the_open_page_and_hides_what_is_not_allowed(client):
    user = get_user_model().objects.create_user("helper", is_staff=True)
    user.user_permissions.add(Permission.objects.get(codename="view_mediaimage"))
    client.force_login(user)
    response = client.get(reverse("admin:core_mediaimage_changelist"))
    assert menu(response) == [(fa("Shared settings and content"), CORE_ITEMS[1:2])]
    assert response.context["sidebar_navigation"][0]["items"][0]["active"]


def test_form_has_one_tab_for_each_language(fateme):
    html = fateme.get(f"{LIST_URL}add/").content.decode()
    form = fateme.get(f"{LIST_URL}add/").context["adminform"]
    tabs = {str(name): options["fields"] for name, options in form.fieldsets}
    assert list(tabs) == [fa("Publishing"), fa("Persian"), fa("English")]
    persian, english = list(tabs.values())[1:]
    assert persian[:3] == ["title_fa", "summary_fa", "body_md_fa"]
    assert english == [name.replace("_fa", "_en") for name in persian]
    # Every field that can be edited is in one of the tabs.
    editable = {field.name for field in Article._meta.fields if field.editable} - {"id"}
    translated = {name.removesuffix("_fa") for name in persian}
    assert editable - translated <= {name for fields in tabs.values() for name in fields}
    # The translation package would load its own tabs from another site.
    assert "jquery-ui" not in html
    assert "https://" not in html.replace("https://www.w3.org", "")


def test_labels_name_the_language_only_where_both_are_together(fateme):
    SiteSettings().save()

    def labels(url):
        return [str(field.label) for field in fateme.get(url).context["adminform"].form]

    title = fa("title")
    assert labels(f"{LIST_URL}add/").count(title) == 2
    settings_labels = labels(reverse("admin:core_sitesettings_change", args=[1]))
    assert settings_labels[0].endswith(f"({fa('Persian')})")
    assert settings_labels[1].endswith(f"({fa('English')})")
    assert not any("[" in label for label in settings_labels)


def test_dates_are_shown_in_jalali(fateme):
    article = ArticleFactory(published_at=datetime(2026, 3, 21, 9, tzinfo=UTC))
    Article.objects.filter(pk=article.pk).update(updated_at=datetime(2026, 4, 21, 9, tzinfo=UTC))
    assert "۱ فروردین ۱۴۰۵" in fateme.get(LIST_URL).content.decode()
    page = fateme.get(f"{LIST_URL}{article.pk}/change/").content.decode()
    assert "۱ فروردین ۱۴۰۵" in page
    assert "۱ اردیبهشت ۱۴۰۵" in page


def test_new_item_and_draft_without_a_date_have_no_jalali_date(fateme):
    ArticleFactory(status="draft", published_at=None)
    assert fateme.get(LIST_URL).status_code == 200
    assert fateme.get(f"{LIST_URL}add/").status_code == 200


def test_button_asks_first_and_then_updates_all_texts(fateme):
    article = ArticleFactory(body_md_fa="متن")
    Article.objects.filter(pk=article.pk).update(body_html_fa="old")
    for url in [LIST_URL, reverse("admin:core_mediaimage_changelist")]:
        assert "update-all-texts/" in fateme.get(url).content.decode()

    assert fa("Update all texts") in fateme.get(UPDATE_URL).content.decode()
    article.refresh_from_db()
    assert article.body_html_fa == "old"

    response = fateme.post(UPDATE_URL, {"_form_submitted": "True"})
    assert response.headers["HX-Redirect"] == LIST_URL
    article.refresh_from_db()
    assert article.body_html_fa == "<p>متن</p>\n"
    message = fa("%(checked)s texts were checked and %(changed)s of them changed.")
    page = fateme.get(LIST_URL).content.decode()
    assert message % {"checked": "۱", "changed": "۱"} in page


def test_button_names_the_texts_that_failed(fateme, monkeypatch):
    ArticleFactory(title_fa="خراب")

    def fail(item, index):
        raise ValueError

    monkeypatch.setattr(rerender, "rerender_item", fail)
    fateme.post(UPDATE_URL, {"_form_submitted": "True"})
    page = fateme.get(LIST_URL).content.decode()
    assert fa("These texts could not be updated: %s") % "خراب" in page


def test_button_is_only_for_people_who_can_change_the_texts(client):
    user = get_user_model().objects.create_user("helper", is_staff=True)
    user.user_permissions.add(Permission.objects.get(codename="view_article"))
    client.force_login(user)
    assert "update-all-texts/" not in client.get(LIST_URL).content.decode()
    assert client.post(UPDATE_URL, {"_form_submitted": "True"}).status_code == 403


def test_every_admin_page_opens(fateme):
    article = ArticleFactory()
    SiteSettings().save()
    user = get_user_model().objects.get()
    for url in [
        "/admin/",
        LIST_URL,
        f"{LIST_URL}add/",
        f"{LIST_URL}{article.pk}/change/",
        f"{LIST_URL}{article.pk}/history/",
        f"{LIST_URL}{article.pk}/delete/",
        reverse("admin:core_sitesettings_change", args=[1]),
        reverse("admin:core_mediaimage_changelist"),
        reverse("admin:core_mediaimage_add"),
        reverse("admin:auth_user_changelist"),
        reverse("admin:auth_user_add"),
        reverse("admin:auth_user_change", args=[user.pk]),
        reverse("admin:auth_user_password_change", args=[user.pk]),
        reverse("admin:password_change"),
    ]:
        response = fateme.get(url)
        assert response.status_code == 200, url
        assert 'lang="fa" dir="rtl" class="light"' in response.content.decode(), url


def test_user_form_can_be_saved(fateme):
    user = get_user_model().objects.get()
    data = {"username": "fateme", "email": "a@example.com", "first_name": "فاطمه"}
    flags = {"is_active": "on", "is_staff": "on", "is_superuser": "on"}
    response = fateme.post(
        reverse("admin:auth_user_change", args=[user.pk]), {**data, **flags}, follow=True
    )
    assert response.redirect_chain
    user.refresh_from_db()
    assert (user.first_name, user.is_superuser) == ("فاطمه", True)
    assert Group.objects.count() == 0


def test_every_admin_color_is_from_the_palette():
    """A color is allowed if it is on the line between two colors of the palette."""

    def channels(color):
        # Unfold rewrites the colors of the settings to this form when it uses them.
        if color.startswith("rgb("):
            return [int(part) for part in color[4:-1].split(",")]
        return [int(color[start : start + 2], 16) for start in (1, 3, 5)]

    palette = [
        channels(color)
        for color in ["#bec5ca", "#f6d9c8", "#f0803c", "#f8f7f4", "#444441", "#ffffff", "#e4e5e2"]
    ]

    def is_mix(color):
        return any(
            all(
                abs(first[i] + (second[i] - first[i]) * step / 100 - color[i]) <= 2
                for i in range(3)
            )
            for first in palette
            for second in palette
            for step in range(101)
        )

    colors = {color for shades in UNFOLD["COLORS"].values() for color in shades.values()}
    assert [color for color in sorted(colors) if not is_mix(channels(color))] == []
    assert not is_mix(channels("#dcfce7"))


@pytest.mark.skipif(not shutil.which("msgen"), reason="gettext is not installed")
def test_every_unfold_text_has_a_persian_translation(tmp_path):
    ignore = shutil.ignore_patterns("contrib", "static", "__pycache__")
    shutil.copytree(Path(unfold.__file__).parent, tmp_path / "unfold", ignore=ignore)
    (tmp_path / "locale").mkdir()
    env = {key: value for key, value in os.environ.items() if key != "DJANGO_SETTINGS_MODULE"}
    # Collect the texts of Unfold, and use every text as its own translation to read them all.
    for command in [
        [sys.executable, "-m", "django", "makemessages", "-l", "fa"],
        [shutil.which("msgen"), "-o", "all.po", "locale/fa/LC_MESSAGES/django.po"],
        [shutil.which("msgfmt"), "-o", "all.mo", "all.po"],
    ]:
        subprocess.run(command, cwd=tmp_path, env=env, check=True, capture_output=True)  # noqa: S603
    with (tmp_path / "all.mo").open("rb") as file:
        texts = set(gettext.GNUTranslations(file)._catalog) - {""}
    assert len(texts) > 100

    def translate(text):
        if isinstance(text, tuple):
            return translation.ngettext(text[0], text[0], text[1] + 1)
        return translation.gettext(text)

    with translation.override("fa"):
        missing = [
            text
            for text in texts
            if translate(text) == (text[0] if isinstance(text, tuple) else text)
        ]
    assert sorted(missing, key=str) == sorted(DEVELOPER_TEXTS)


def test_images_have_a_menu_icon_and_the_code_to_copy(fateme):
    MediaImage(name="wave.png", image="images/wave.png", width=1, height=1).save()
    page = fateme.get(reverse("admin:core_mediaimage_changelist"))
    assert "![[wave.png]]" in page.content.decode()
    assert page.context["sidebar_navigation"][0]["items"][1]["icon"] == "image"


def get_direction(page, name):
    """Return the direction of a form field, or None if it follows the Persian page."""
    field = re.search(rf'<(?:input|textarea)[^>]* name="{name}"[^>]*>', page)[0]
    found = re.search(r' dir="(\w+)"', field)
    return found and found[1]


@pytest.mark.parametrize(
    ("url", "english", "others"),
    [
        (
            "/admin/core/sitesettings/add/",
            ["site_name_en", "intro_en", "footer_text_en"],
            ["site_name_fa", "intro_fa", "footer_text_fa", "telegram_url"],
        ),
        ("/admin/contact/service/add/", ["title_en", "description_en"], ["title_fa"]),
        (
            "/admin/resume/experience/add/",
            ["title_en", "description_en"],
            ["title_fa", "description_fa", "start_year_gregorian"],
        ),
        ("/admin/resume/resumeprofile/add/", ["intro_en"], ["intro_fa", "pdf_en"]),
        # The Markdown editor sets its own direction.
        (f"{LIST_URL}add/", ["title_en", "summary_en"], ["title_fa", "body_md_en", "body_md_fa"]),
    ],
)
def test_english_texts_are_written_from_left_to_right(fateme, url, english, others):
    page = fateme.get(url).content.decode()
    assert {name: get_direction(page, name) for name in english} == dict.fromkeys(english, "ltr")
    assert {name: get_direction(page, name) for name in others} == dict.fromkeys(others)


def test_phone_help_text_keeps_the_number_left_to_right(fateme):
    page = fateme.get("/admin/core/sitesettings/add/").content.decode()
    assert '<span dir="ltr">+98 000 000 0000</span>. در سایت نمایش داده می‌شود.' in page


def get_count(page):
    return " ".join(
        re.search(r'<div class="py-4" data-count>(.*?)</div>', page, re.DOTALL)[1].split()
    )


@pytest.mark.parametrize(("number", "shown"), [(0, "۰"), (1, "۱"), (12, "۱۲")])
def test_count_of_a_list_is_in_correct_persian(fateme, number, shown):
    ArticleFactory.create_batch(number)
    page = fateme.get(LIST_URL).content.decode()
    assert get_count(page) == f"{shown} {Article._meta.verbose_name}"


def test_every_list_uses_the_same_count(fateme):
    urls = [
        reverse(f"admin:{model._meta.app_label}_{model._meta.model_name}_changelist")
        for model in admin.site._registry
    ]
    # A model with one row has no list.
    pages = [response for url in urls if (response := fateme.get(url)).status_code == 200]
    assert len(pages) > 8
    for response in pages:
        with translation.override("fa"):
            name = str(response.context["cl"].opts.verbose_name)
        assert re.fullmatch(rf"[۰-۹]+ {re.escape(name)}", get_count(response.content.decode()))


def test_action_bar_counts_all_pages_with_persian_digits(fateme, monkeypatch):
    monkeypatch.setattr(admin.site.get_model_admin(Article), "list_per_page", 2)
    ArticleFactory.create_batch(3)
    page = fateme.get(LIST_URL).content.decode()
    assert 'data-actions-icnt="2" data-text="# از ۲ انتخاب شده"' in page
    assert "هر ۳ مورد انتخاب شده" in page
    assert f"انتخاب هر ۳ {Article._meta.verbose_name}" in page


def test_changed_parts_of_unfold_are_the_ones_we_copied():
    """If this fails after an update, compare our two templates with the new files of Unfold."""
    folder = Path(unfold.__file__).parent / "templates"
    codes = {
        name: hashlib.sha256((folder / name).read_bytes()).hexdigest()[:16]
        for name in ["admin/actions.html", "unfold/helpers/pagination_default.html"]
    }
    assert codes == {
        "admin/actions.html": "4cb3331602a67fa1",
        "unfold/helpers/pagination_default.html": "fad73d3c053476ef",
    }
