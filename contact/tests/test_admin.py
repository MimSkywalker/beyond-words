"""The services and the messages in the panel."""

import re
from datetime import UTC, datetime, timedelta
from html import unescape

import pytest
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.urls import reverse
from django.utils import timezone

from contact.models import ContactMessage, Service
from core.models import SiteSettings
from tests.utils import fa

from .factories import ContactMessageFactory, ServiceFactory

pytestmark = pytest.mark.django_db

SERVICES = "/admin/contact/service/"
MESSAGES = "/admin/contact/contactmessage/"


@pytest.fixture(autouse=True)
def no_services(db):
    Service.objects.all().delete()


@pytest.fixture
def fateme(client):
    user = get_user_model().objects.create_superuser("fateme", password="test")  # noqa: S106
    client.force_login(user)
    return client


def read(response):
    return unescape(response.content.decode())


def get_text(html):
    return " ".join(re.sub(r"<[^>]+>", " ", html).split())


def rows(response):
    html = read(response).replace("drag_indicator", "")  # The name of the icon of the handle.
    return [get_text(row) for row in re.findall(r'<tr class="data-row.*?</tr>', html, re.DOTALL)]


def badge(response):
    """Return the number next to the messages in the menu, as it is on the page."""
    menu = re.search(rf'<a[^>]*href="{MESSAGES}"[^>]*>(.*?)</a>', read(response), re.DOTALL)[1]
    found = re.search(r'<span class="sidebar-badge[^>]*>(.*?)</span>', menu, re.DOTALL)
    return found and found[1].strip()


def test_contact_is_in_the_menu(fateme):
    groups = fateme.get("/admin/").context["sidebar_navigation"]
    group = next(group for group in groups if group["title"] == fa("Contact"))
    assert [item["title"] for item in group["items"]] == [fa("messages"), fa("services")]
    icons = [item["icon"] for item in group["items"]]
    assert len(set(icons)) == 2 and "article" not in icons


def test_every_label_is_persian(fateme):
    service, message = ServiceFactory(), ContactMessageFactory()
    texts = []
    for url in [f"{SERVICES}add/", f"{SERVICES}{service.pk}/change/"]:
        form = fateme.get(url).context["adminform"]
        texts += [str(name) for name, _options in form.fieldsets]
        texts += [str(options.get("description") or "") for _name, options in form.fieldsets]
        for field in form.form:
            texts += [str(field.label), str(field.help_text)]
            texts += [get_text(str(text)) for _, text in getattr(field.field, "choices", [])]
    page = read(fateme.get(f"{MESSAGES}{message.pk}/change/"))
    texts += [get_text(label) for label in re.findall(r"<label.*?</label>", page, re.DOTALL)]
    for url in [SERVICES, MESSAGES]:
        for column in fateme.get(url).context["cl"].list_display:
            model_admin = fateme.get(url).context["cl"].model_admin
            title = getattr(getattr(model_admin, column, None), "short_description", "")
            texts.append(get_text(str(title)))
    assert len(texts) > 40
    assert [text for text in texts if re.search("[A-Za-z]", text)] == []


# Services

SERVICE = {
    "title_fa": "خدمت تازه",
    "title_en": "",
    "description_fa": "",
    "description_en": "",
    "icon": "globe",
}


def test_service_is_added_edited_and_deleted(fateme):
    first = ServiceFactory()
    assert fateme.post(f"{SERVICES}add/", SERVICE).status_code == 302
    added = Service.objects.last()
    assert (added.title_fa, added.icon, added.order) == ("خدمت تازه", "globe", first.order + 1)

    url = f"{SERVICES}{added.pk}/change/"
    assert fateme.post(url, SERVICE | {"title_en": "New", "icon": "mic"}).status_code == 302
    added.refresh_from_db()
    assert (added.title_en, added.icon, added.order) == ("New", "mic", first.order + 1)

    message = ContactMessageFactory(service=added, subject=added.title_fa)
    url = f"{SERVICES}{added.pk}/delete/"
    assert fateme.get(url).status_code == 200
    assert fateme.post(url, {"post": "yes"}).status_code == 302
    assert list(Service.objects.all()) == [first]
    message.refresh_from_db()
    assert (message.service, message.subject) == (None, "خدمت تازه")


@pytest.mark.parametrize("change", [{"title_fa": ""}, {"icon": ""}, {"icon": "rocket"}])
def test_service_needs_a_persian_title_and_a_known_icon(fateme, change):
    response = fateme.post(f"{SERVICES}add/", SERVICE | change)
    assert response.status_code == 200
    assert set(response.context["adminform"].form.errors) == set(change)
    assert not Service.objects.exists()


def test_every_icon_can_be_chosen_by_its_picture(fateme):
    page = read(fateme.get(f"{SERVICES}add/"))
    options = re.findall(r'<input type="radio" name="icon".*?</label>', page, re.DOTALL)
    assert len(options) == len(Service.Icon.choices)
    assert all("<svg" in option for option in options)


def test_list_shows_the_english_status_and_no_filter(fateme):
    ServiceFactory(title_fa="یک")
    ServiceFactory(title_fa="دو", description_en="")
    ServiceFactory(title_fa="سه", title_en="")
    response = fateme.get(SERVICES)
    statuses = ["Shown", "Shown, but incomplete", "Not shown"]
    for row, title, status in zip(rows(response), ["یک", "دو", "سه"], statuses, strict=True):
        assert row == f"{fa('People')} {title} {fa(status)}"
    changelist = response.context["cl"]
    assert not changelist.has_filters and not changelist.search_fields
    assert fa("To change the order, drag a row by the handle at its start, then press “Save”.") in (
        read(response)
    )


def test_new_order_is_saved_and_is_on_the_site(fateme):
    SiteSettings(show_contact=True).save()
    items = [ServiceFactory(title_fa=title) for title in ["یک", "دو", "سه"]]
    data = {"form-TOTAL_FORMS": 3, "form-INITIAL_FORMS": 3, "_save": "1"}
    for row, (item, order) in enumerate(zip(items, [2, 0, 1], strict=True)):
        data |= {f"form-{row}-id": item.pk, f"form-{row}-order": order}
    assert fateme.post(SERVICES, data).status_code == 302
    page = read(fateme.get("/fa/contact/"))
    assert re.findall(r"<h3[^>]*>(.*?)</h3>", page) == ["دو", "سه", "یک"]


# Messages


def test_list_shows_the_newest_first_with_its_state_and_jalali_time(fateme):
    ContactMessageFactory(
        name="Old", is_read=True, created_at=datetime(2026, 1, 1, 21, 5, tzinfo=UTC)
    )
    ContactMessageFactory(name="New", created_at=datetime(2026, 3, 21, 9, 0, tzinfo=UTC))
    new, old = rows(fateme.get(MESSAGES))
    assert new.startswith("New خدمت نمونه sender@example.com ۱ فروردین ۱۴۰۵، ۱۲:۳۰")
    assert new.endswith(fa("Unread"))
    assert "۱۲ دی ۱۴۰۴، ۰۰:۳۵" in old and old.endswith(fa("Read"))


def test_opening_a_message_marks_it_read_and_the_menu_is_already_right(fateme):
    first, second = ContactMessageFactory.create_batch(2)
    assert badge(fateme.get(MESSAGES)) == "۲"
    first.refresh_from_db()
    assert first.is_read is False  # The list alone does not read anything.

    page = fateme.get(f"{MESSAGES}{first.pk}/change/")
    assert page.status_code == 200
    assert badge(page) == "۱"
    first.refresh_from_db()
    assert first.is_read is True
    assert badge(fateme.get(f"{MESSAGES}{second.pk}/change/")) is None
    assert badge(fateme.get("/admin/")) is None


def test_action_marks_messages_unread_again(fateme):
    messages = ContactMessageFactory.create_batch(3, is_read=True)
    chosen = [message.pk for message in messages[:2]]
    data = {"action": "mark_as_unread", "_selected_action": chosen}
    page = fateme.post(MESSAGES, data, follow=True)
    assert fa("Mark as unread") in read(page)
    assert "۲ پیام خوانده‌نشده شد." in read(page)
    assert badge(page) == "۲"
    assert set(ContactMessage.objects.filter(is_read=False).values_list("pk", flat=True)) == set(
        chosen
    )


def test_message_cannot_be_added_or_edited(fateme):
    message = ContactMessageFactory()
    before = ContactMessage.objects.values().get()
    url = f"{MESSAGES}{message.pk}/change/"
    changed = {"name": "x", "body": "x", "subject": "x", "email": "x@example.com", "_save": "1"}

    assert fateme.get(f"{MESSAGES}add/").status_code == 403
    assert fateme.post(f"{MESSAGES}add/", changed).status_code == 403
    assert f"{MESSAGES}add/" not in read(fateme.get(MESSAGES))

    assert fateme.post(url, changed).status_code == 403
    assert ContactMessage.objects.values().get() == before
    page = read(fateme.get(url))
    form = page[page.index('id="contactmessage_form"') :].split("</form>")[0]
    assert not re.findall(r'<(?:input|textarea|select)[^>]*name="(?!csrf)', form)
    assert 'name="_save"' not in page


def test_message_shows_everything_but_the_code_of_the_address(fateme):
    code = "c0de" * 16
    message = ContactMessageFactory(ip_hash=code, language="en", body="First\n<b>Second</b>")
    pages = [
        MESSAGES,
        *[f"{MESSAGES}{message.pk}/{page}/" for page in ["change", "history", "delete"]],
    ]
    for url in pages:
        response = fateme.get(url)
        assert response.status_code == 200
        assert code not in read(response)
        assert fa("code made from the IP address") not in read(response)
    source = fateme.get(pages[1]).content.decode()
    assert "First\n&lt;b&gt;Second&lt;/b&gt;" in source
    for text in [message.name, message.subject, fa("English"), fa("message text")]:
        assert text in unescape(source)


def test_addresses_and_phones_are_left_to_right(fateme):
    message = ContactMessageFactory(email="a?bcc=b&c@example.com", phone="+98 000")
    assert '<span dir="ltr">a?bcc=b&c@example.com</span>' in read(fateme.get(MESSAGES))
    page = read(fateme.get(f"{MESSAGES}{message.pk}/change/"))
    assert '<span dir="ltr">+98 000</span>' in page
    # The address of a visitor cannot add another receiver to the answer.
    assert '<a href="mailto:a%3Fbcc%3Db%26c@example.com" dir="ltr"' in page

    page = read(fateme.get(reverse("admin:core_sitesettings_add")))
    for name in ["email", "message_email", "phone"]:
        assert 'dir="ltr"' in re.search(rf'<input[^>]* name="{name}"[^>]*>', page)[0]


@pytest.mark.parametrize(
    ("body", "direction"),
    [
        ("سلام، یک پرسش دارم.", "rtl"),
        ("IPA چیست و چگونه خوانده می‌شود؟", "rtl"),
        ("Hello, I have a question.", "ltr"),
    ],
)
def test_message_has_the_direction_of_its_language(fateme, body, direction):
    message = ContactMessageFactory(body=body)
    page = read(fateme.get(f"{MESSAGES}{message.pk}/change/"))
    assert f'<div class="visitor-text" dir="{direction}">{body}</div>' in page


def test_messages_are_deleted_one_by_one_or_together(fateme):
    messages = ContactMessageFactory.create_batch(3)
    page = read(fateme.get(f"{MESSAGES}{messages[0].pk}/change/"))
    url = f"{MESSAGES}{messages[0].pk}/delete/"
    assert url in page
    assert fateme.post(url, {"post": "yes"}).status_code == 302
    assert ContactMessage.objects.count() == 2
    data = {
        "action": "delete_selected",
        "_selected_action": [message.pk for message in messages[1:]],
        "post": "yes",
    }
    assert fateme.post(MESSAGES, data).status_code == 302
    assert not ContactMessage.objects.exists()


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("is_read__exact=0", ["Second"]),
        ("is_read__exact=1", ["First"]),
        ("q=First", ["First"]),
        ("q=one@example.com", ["First"]),
        ("q=000 111", ["Second"]),
        ("q=معناشناسی", ["Second"]),
        ("q=کارگاه", ["First"]),
        ("q=nothing", []),
        ("is_read__exact=0&q=First", []),
    ],
)
def test_filter_and_search(fateme, query, expected):
    ContactMessageFactory(name="First", email="one@example.com", subject="کارگاه", is_read=True)
    ContactMessageFactory(name="Second", phone="000 111", body="دربارهٔ معناشناسی")
    assert [row.split()[0] for row in rows(fateme.get(f"{MESSAGES}?{query}"))] == expected


def test_filter_has_persian_choices(fateme):
    ContactMessageFactory()
    page = read(fateme.get(MESSAGES))
    for query, label in [("0", "Unread"), ("1", "Read")]:
        assert re.search(rf'is_read__exact={query}"[^>]*>\s*{fa(label)}\s*<', page)


def test_number_in_the_menu_is_only_for_people_who_can_see_the_messages(client):
    ContactMessageFactory()
    user = get_user_model().objects.create_user("helper", is_staff=True)
    user.user_permissions.add(Permission.objects.get(codename="view_service"))
    client.force_login(user)
    assert "sidebar-badge" not in read(client.get("/admin/"))
    message = ContactMessage.objects.get()
    assert client.get(f"{MESSAGES}{message.pk}/change/").status_code == 403
    message.refresh_from_db()
    assert message.is_read is False


@pytest.mark.parametrize("number", ["999999", "x"])
def test_unknown_message_goes_back_to_the_start_page(fateme, number):
    assert fateme.get(f"{MESSAGES}{number}/change/").url == "/admin/"


def test_reading_and_deleting_do_not_change_the_limit_code(fateme):
    message = ContactMessageFactory(ip_hash="a" * 64, created_at=timezone.now() - timedelta(1))
    before = (message.ip_hash, message.created_at)
    fateme.get(f"{MESSAGES}{message.pk}/change/")
    message.refresh_from_db()
    assert (message.ip_hash, message.created_at) == before


# The link in the email


@pytest.mark.parametrize("host", ["localhost:8001", "www.example.com"])
def test_link_in_the_email_opens_the_message(client, mailoutbox, settings, host):
    settings.ALLOWED_HOSTS = ["localhost", "www.example.com"]
    SiteSettings(show_contact=True, message_email="private@example.com").save()
    data = {"name": "Sample", "email": "a@example.com", "subject": "other", "body": "Body text"}
    client.post("/en/contact/", data, headers={"host": host})
    message = ContactMessage.objects.get()
    url = f"http://{host}{MESSAGES}{message.pk}/change/"
    (email,) = mailoutbox
    assert re.search(rf": {re.escape(url)}$", email.body, re.MULTILINE)
    assert f'<a href="{url}"' in email.alternatives[0][0]

    # Without a login, the panel asks for it first and then goes to the message.
    path = url.removeprefix(f"http://{host}")
    assert client.get(path, headers={"host": host}).url == f"/admin/login/?next={path}"
    get_user_model().objects.create_superuser("fateme", password="test")  # noqa: S106
    login = {"username": "fateme", "password": "test", "next": path}
    page = client.post(f"/admin/login/?next={path}", login, follow=True, headers={"host": host})
    assert page.redirect_chain == [(path, 302)]
    assert "Body text" in read(page)
