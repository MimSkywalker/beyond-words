"""The parts around every page: header, footer, and the shared components."""

import re
from datetime import UTC, datetime

import pytest
from django.conf import settings
from django.template import Context, Template
from django.template.loader import render_to_string
from django.utils import translation

from contact.models import Service
from core.models import SiteSettings
from core.templatetags.icons import icon
from school.platforms import PLATFORMS
from tests.testapp.factories import ArticleFactory
from tests.utils import fa


def get_part(page, tag):
    return re.search(rf"<{tag}\b.*?</{tag}>", page, re.DOTALL)[0]


def get_text(html):
    return " ".join(re.sub(r"<[^>]+>", " ", html).split())


def test_icon_is_inline_and_hidden_from_screen_readers():
    html = icon("mail", "size-5")
    assert html.startswith('<svg class="icon size-5" viewBox="0 0 24 24" aria-hidden="true"><path')
    assert "license" not in html
    assert "<svg" in Template('{% load icons %}{% icon "phone" %}').render(Context())
    with pytest.raises(FileNotFoundError):
        icon("not-an-icon")


def test_every_icon_file_is_used_and_has_its_license():
    folder = settings.BASE_DIR / "static/vendor/lucide"
    assert "ISC License" in (folder / "LICENSE").read_text(encoding="utf-8")
    sources = [settings.BASE_DIR / "assets/css/input.css"]
    sources += (settings.BASE_DIR / "templates").rglob("*.html")
    text = "\n".join(path.read_text(encoding="utf-8") for path in sources)
    names = {path.stem for path in folder.glob("*.svg")}
    used = set(re.findall(r'{% icon "([\w-]+)"', text)) | set(
        re.findall(r"vendor/lucide/([\w-]+)\.svg", text)
    )
    # Fateme chooses these in the panel, so no template names them.
    used |= set(Service.Icon.values)
    # The template of the podcast links takes the icon from this list.
    used |= {platform.icon for platform in PLATFORMS}
    assert used == names


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("phone", "link"),
    [
        ("+98 912 000 0000", "+989120000000"),
        ("0912-000 (0000)", "09120000000"),
        ("+۹۸ ۹۱۲ ۰۰۰", "+98912000"),
        ("", ""),
        ("-", ""),
    ],
)
def test_phone_link_has_only_latin_digits(client, phone, link):
    SiteSettings(phone=phone).save()
    assert SiteSettings.load().phone_link == link
    links = re.findall(r'href="tel:([^"]*)"', client.get("/fa/").content.decode())
    # In the menu of small screens and in the footer.
    assert links == ([link] * 2 if link else [])


@pytest.mark.django_db
def test_an_empty_contact_detail_has_no_icon(client):
    SiteSettings(email="fateme@example.com").save()
    page = client.get("/en/").content.decode()
    assert page.count('href="mailto:fateme@example.com"') == 2
    assert "tel:" not in page

    SiteSettings().save()
    assert "mailto:" not in client.get("/en/").content.decode()


@pytest.mark.django_db
def test_contact_icons_have_a_name_for_screen_readers(client):
    SiteSettings(email="fateme@example.com", phone="+98 000").save()
    footer = get_part(client.get("/fa/").content.decode(), "footer")
    assert f'aria-label="{fa("Email")}: fateme@example.com"' in footer
    assert f'aria-label="{fa("Phone")}: +98 000"' in footer


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("language", "moment", "texts"),
    [
        (
            "en",
            datetime(2026, 12, 31, 21, tzinfo=UTC),  # Already the new year in Tehran.
            [
                "© 2027 Fateme Ebrahimipur. All rights reserved.",
                "Designed and built by Mohammad Moghaddamnezhad",
            ],
        ),
        (
            "fa",
            datetime(2026, 12, 22, 9, tzinfo=UTC),
            ["© ۱۴۰۵ فاطمه ابراهیمی‌پور. تمامی حقوق محفوظ است.", "طراحی و ساخت: محمد مقدم‌نژاد"],
        ),
    ],
)
def test_footer_year_and_credit(client, monkeypatch, language, moment, texts):
    monkeypatch.setattr("django.utils.timezone.now", lambda: moment)
    footer = get_part(client.get(f"/{language}/").content.decode(), "footer")
    for text in texts:
        assert text in get_text(footer)
    assert re.search(r"<strong>[^<]+</strong>", footer)


@pytest.mark.django_db
@pytest.mark.parametrize(
    ("language", "name"), [("fa", "محمد مقدم‌نژاد"), ("en", "Mohammad Moghaddamnezhad")]
)
def test_only_the_name_in_the_credit_is_a_link(client, language, name):
    footer = get_part(client.get(f"/{language}/").content.decode(), "footer")
    links = re.findall(r'<a href="(https?:[^"]*)"[^>]*>(.*?)</a>', footer)
    assert links == [("http://momone.ir/", f"<strong>{name}</strong>")]


@pytest.mark.django_db
def test_header_marks_the_current_page_and_language(client):
    SiteSettings(show_school=True).save()
    page = client.get("/en/school/").content.decode()
    header = get_part(page, "header")
    assert re.findall(r'<a href="([^"]+)" aria-current="page"', page) == ["/en/school/"]
    switch = re.search(r'<div class="language-switch".*?</div>', header, re.DOTALL)[0]
    assert get_text(re.search(r'<span aria-current="true">.*</span>', switch)[0]) == "English EN"
    assert 'href="/fa/school/" lang="fa" hreflang="fa"' in switch
    # Persian is always the first one.
    assert switch.index("/fa/school/") < switch.index("English")


@pytest.mark.django_db
@pytest.mark.parametrize("language", ["fa", "en"])
def test_menu_button_works_only_with_its_script(client, language):
    header = get_part(client.get(f"/{language}/").content.decode(), "header")
    button = re.search(r"<button[^>]*>", header)[0]
    assert button.endswith(" hidden>")
    assert 'type="button"' in button
    assert 'aria-expanded="false"' in button
    assert f'id="{re.search(r'aria-controls="([^"]+)"', button)[1]}"' in header
    for message in ["Open the menu", "Close the menu"]:
        assert (fa(message) if language == "fa" else message) in button


def test_section_title_levels_and_sizes():
    def render(**context):
        return get_text_and_tag(render_to_string("components/section_title.html", context))

    def get_text_and_tag(html):
        return re.search(r'<(h\d) class="([^"]+)">([^<]+)</h\d>', html).groups()

    assert render(title="A", level=1) == ("h1", "section-title", "A")
    assert render(title="<b>", size="large") == (
        "h2",
        "section-title section-title-large",
        "&lt;b&gt;",
    )


def test_buttons():
    template = "components/button.html"
    outline = render_to_string(template, {"url": "/a/", "text": "More", "arrow": True})
    assert 'href="/a/"' in outline
    assert "button-outline" in outline
    # The arrow points to the reading direction.
    assert "rtl:-scale-x-100" in outline
    primary = render_to_string(template, {"url": "/a/", "text": "More", "style": "primary"})
    assert "button-primary" in primary
    assert "<svg" not in primary


@pytest.mark.django_db
def test_card_of_an_item(monkeypatch):
    article = ArticleFactory(translated=True, summary_en="Short", title_en="Syntax")
    with translation.override("en"):
        article.refresh_from_db()
        article.get_absolute_url = lambda: "/en/syntax/"
        plain = render_to_string("components/content_card.html", {"item": article})
        article.cover = "covers/a.png"
        # The file does not exist, so its size cannot be read. The class is shared by all images.
        for side in ("width", "height"):
            monkeypatch.setattr(type(article.cover), side, 10)
        full = render_to_string("components/content_card.html", {"item": article, "label": "Sound"})
    assert get_text(plain) == "Syntax Short December 9, 2026 1 min read"
    assert "<img" not in plain
    assert get_text(full) == "Sound Syntax Short December 9, 2026 1 min read"
    assert 'alt=""' in full
