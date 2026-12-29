from datetime import timedelta
from io import BytesIO, StringIO

import pytest
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import CommandError, call_command
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from core import rerender
from core.models import MediaImage, SiteSettings
from tests.testapp.factories import ArticleFactory
from tests.testapp.models import Article
from tests.utils import fa

pytestmark = [pytest.mark.django_db, pytest.mark.urls("tests.testapp.root_urls")]

LINK = '<a href="/fa/articles/{}/">نحو</a>'


@pytest.fixture(autouse=True)
def journal_is_on():
    SiteSettings(show_journal=True).save()


@pytest.fixture
def fateme(client):
    user = get_user_model().objects.create_superuser("fateme", password="test")  # noqa: S106
    client.force_login(user)
    return client


@pytest.fixture
def send(fateme, django_capture_on_commit_callbacks):
    """Send an admin form, and run what waits for the end of the transaction."""

    def run(url, data=None):
        with django_capture_on_commit_callbacks(execute=True):
            response = fateme.post(url, data or {})
        assert response.status_code == 302, response.context["errors"]
        return response

    return run


def admin_url(obj, page="change"):
    args = [] if page in ("add", "changelist") else [obj.pk]
    return reverse(f"admin:{obj._meta.app_label}_{obj._meta.model_name}_{page}", args=args)


def article_data(article, **changes):
    published_at = timezone.localtime(changes.pop("published_at", article.published_at))
    data = {
        "title_fa": article.title_fa,
        "title_en": article.title_en,
        "slug": article.slug,
        "status": article.status,
        "summary_fa": article.summary_fa or "",
        "body_md_fa": article.body_md_fa,
        "body_md_en": article.body_md_en or "",
        "published_at_0": published_at.strftime("%Y-%m-%d"),
        "published_at_1": published_at.strftime("%H:%M:%S"),
        **({"show_in_english": "on"} if article.show_in_english else {}),
        **changes,
    }
    return {name: value for name, value in data.items() if value is not None}


def png(color="black"):
    output = BytesIO()
    Image.new("RGB", (20, 10), color).save(output, format="PNG")
    return SimpleUploadedFile("wave.png", output.getvalue(), content_type="image/png")


def html(article, language="fa"):
    return getattr(Article.objects.get(pk=article.pk), f"body_html_{language}")


@pytest.fixture
def target():
    return ArticleFactory(slug="target", title_fa="نحو", title_en="Syntax", translated=True)


@pytest.fixture
def reader(target):
    """An item with a link to the target in both languages."""
    article = ArticleFactory(body_md_fa="[[نحو]]", body_md_en="[[Syntax]]")
    assert LINK.format("target") in article.body_html_fa
    assert '<a href="/en/articles/target/">' in article.body_html_en
    return article


@pytest.mark.parametrize(
    ("change", "persian", "english"),
    [
        ({"title_fa": "صرف"}, "<p>نحو</p>\n", None),
        ({"title_en": "Morphology"}, None, "<p>Syntax</p>\n"),
        ({"slug": "new"}, f"<p>{LINK.format('new')}</p>\n", None),
        ({"status": "draft"}, "<p>نحو</p>\n", "<p>Syntax</p>\n"),
        ({"published_at": timezone.now() + timedelta(days=9)}, "<p>نحو</p>\n", "<p>Syntax</p>\n"),
        ({"show_in_english": None}, None, "<p>Syntax</p>\n"),
    ],
    ids=lambda value: "-".join(value) if isinstance(value, dict) else "",
)
def test_changing_an_item_updates_the_links_to_it(send, target, reader, change, persian, english):
    before = {language: html(reader, language) for language in ["fa", "en"]}
    send(admin_url(target), article_data(target, **change))
    assert html(reader) == (persian or before["fa"])
    if english:
        assert html(reader, "en") == english


def test_adding_an_item_makes_the_links_to_it(send):
    reader = ArticleFactory(body_md_fa="[[نحو]]")
    assert html(reader) == "<p>نحو</p>\n"
    new = ArticleFactory.build(title_fa="نحو", slug="target")
    send(admin_url(new, "add"), article_data(new))
    assert LINK.format("target") in html(reader)


def test_deleting_an_item_removes_the_links_to_it(send, target, reader):
    send(admin_url(target, "delete"), {"post": "yes"})
    assert (html(reader), html(reader, "en")) == ("<p>نحو</p>\n", "<p>Syntax</p>\n")


def test_deleting_selected_items_removes_the_links_to_them(send, target, reader):
    data = {"action": "delete_selected", "_selected_action": [target.pk], "post": "yes"}
    send(admin_url(target, "changelist"), data)
    assert html(reader) == "<p>نحو</p>\n"


def test_section_flag_updates_the_links(send, target, reader):
    url = reverse("admin:core_sitesettings_change", args=[1])
    send(url, {"show_resume": "on", "podcast_category": "Education"})
    assert html(reader) == "<p>نحو</p>\n"
    send(url, {"show_journal": "on", "podcast_category": "Education"})
    assert LINK.format("target") in html(reader)


def test_image_library_updates_the_texts(send):
    reader = ArticleFactory(body_md_fa="![[wave.png]] ![[new.png]]", body_md_en="![[wave.png]]")
    assert html(reader) == ""

    send("/admin/core/mediaimage/add/", {"image": png()})
    image = MediaImage.objects.get()
    assert f'src="{image.image.url}"' in html(reader)
    url, old_address = admin_url(image), image.image.url

    send(url, {"name": "wave.png", "caption_fa": "زیرنویس", "alt_fa": "توضیح"})
    assert "<figcaption>زیرنویس</figcaption>" in html(reader)
    assert 'alt="توضیح"' in html(reader)
    send(url, {"name": "wave.png", "caption_en": "Caption", "alt_en": "Alt"})
    assert "<figcaption>Caption</figcaption>" in html(reader, "en")
    assert 'alt="Alt"' in html(reader, "en")

    send(url, {"name": "wave.png", "image": png("white")})
    image.refresh_from_db()
    assert image.image.url != old_address
    assert f'src="{image.image.url}"' in html(reader)

    send(url, {"name": "new.png"})
    assert (html(reader).count("<img"), html(reader, "en")) == (1, "")
    send(admin_url(image, "delete"), {"post": "yes"})
    assert html(reader) == ""


@pytest.fixture
def runs(monkeypatch):
    calls = []
    monkeypatch.setattr("core.admin.rerender_links_after_commit", calls.append)
    return calls


def test_changes_that_no_link_can_show_start_nothing(send, runs, target):
    send(admin_url(target), article_data(target, summary_fa="خلاصه", body_md_fa="متن تازه"))
    send(
        reverse("admin:core_sitesettings_change", args=[1]),
        {"show_journal": "on", "phone": "1", "podcast_category": "Education"},
    )
    assert runs == []
    send(admin_url(target), article_data(target, title_fa="تازه"))
    assert len(runs) == 1


def test_only_texts_with_double_brackets_are_checked(target, reader):
    plain = ArticleFactory(body_md_fa="[نحو](/a)")
    Article.objects.filter(pk=plain.pk).update(body_html_fa="old")
    only_english = ArticleFactory(body_md_en="[[x]]")
    assert rerender.rerender_content(only_with_links=True).checked == 2
    assert html(plain) == "old"
    assert rerender.rerender_content().checked == 4
    assert html(plain) != "old"
    assert html(only_english, "en") == "<p>x</p>\n"


def test_automatic_update_never_touches_texts_without_double_brackets(send, target, reader):
    plain = ArticleFactory(body_md_fa="[نحو](/a)", body_md_en="Text")
    # An update would replace this value, so it shows whether the item was touched.
    Article.objects.filter(pk=plain.pk).update(body_html_fa="untouched")
    before = Article.objects.filter(pk=plain.pk).values().get()
    send(admin_url(target), article_data(target, slug="new"))
    assert LINK.format("new") in html(reader)
    assert Article.objects.filter(pk=plain.pk).values().get() == before


def test_updating_keeps_the_date_of_the_last_change(target, reader):
    before = Article.objects.values("updated_at", "body_md_fa").get(pk=reader.pk)
    Article.objects.filter(pk=target.pk).update(slug="new")
    result = rerender.rerender_content()
    assert (result.checked, result.changed, result.failed) == (2, 1, [])
    assert LINK.format("new") in html(reader)
    assert Article.objects.values("updated_at", "body_md_fa").get(pk=reader.pk) == before


@pytest.fixture
def broken_reader(monkeypatch, reader):
    """Rendering this item again always fails, but the item can be saved."""
    broken = ArticleFactory(title_fa="خراب", body_md_fa="[[نحو]]")
    render_item = rerender.rerender_item

    def fail_for_one(item, index):
        if item.pk == broken.pk:
            raise RuntimeError("broken")
        return render_item(item, index)

    monkeypatch.setattr(rerender, "rerender_item", fail_for_one)
    return broken


# Real transactions, because the update must come after the commit of the save.
@pytest.mark.django_db(transaction=True)
def test_item_that_fails_loses_nothing_and_gives_a_warning(fateme, target, reader, broken_reader):
    data = article_data(target, slug="new")
    page = fateme.post(admin_url(target), data, follow=True).content.decode()
    target.refresh_from_db()
    assert target.slug == "new"
    assert LINK.format("new") in html(reader)
    assert LINK.format("target") in html(broken_reader)
    message = "Your change is saved, but the links in these texts could not be updated: %s"
    assert fa(message) % "خراب" in page


@pytest.mark.django_db(transaction=True)
def test_complete_failure_loses_nothing_and_gives_a_warning(fateme, target, monkeypatch):
    def fail():
        raise RuntimeError("broken")

    monkeypatch.setattr(rerender, "LinkIndex", fail)
    data = article_data(target, slug="new")
    page = fateme.post(admin_url(target), data, follow=True).content.decode()
    target.refresh_from_db()
    assert target.slug == "new"
    assert (
        fa("Your change is saved, but the links in the other texts could not be updated.") in page
    )


def test_admin_shows_the_warnings_of_the_saved_text(fateme, target):
    data = article_data(target, body_md_fa="![[lost.png]]")
    page = fateme.post(admin_url(target), data, follow=True).content.decode()
    assert fa("The image “{name}” is not in the image library.").format(name="lost.png") in page


def test_command_renders_everything(target, reader):
    Article.objects.update(body_html_fa="old")
    output = StringIO()
    call_command("render_content", stdout=output)
    assert output.getvalue() == "Checked 2 items and changed 2.\n"
    assert LINK.format("target") in html(reader)


def test_command_reports_the_items_that_failed(broken_reader):
    with pytest.raises(CommandError, match="1 items failed.*خراب"):
        call_command("render_content", stdout=StringIO())
