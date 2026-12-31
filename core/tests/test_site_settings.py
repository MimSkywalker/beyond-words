import re

import pytest
from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.db import IntegrityError, connection
from django.urls import reverse
from django.utils import translation

from core.models import SiteSettings
from tests.utils import fa

pytestmark = pytest.mark.django_db


def test_load_returns_defaults_without_creating_a_row():
    site_settings = SiteSettings.load()
    assert site_settings.show_resume is False
    assert site_settings.email == ""
    assert not SiteSettings.objects.exists()


def test_saving_always_uses_the_same_row():
    SiteSettings(site_name_en="First").save()
    SiteSettings(site_name_en="Second").save()
    assert SiteSettings.objects.get().site_name_en == "Second"


def test_the_database_refuses_any_other_row():
    SiteSettings().save()
    with pytest.raises(IntegrityError), connection.cursor() as cursor:
        cursor.execute("UPDATE core_sitesettings SET id = 2")


def test_settings_are_cached_and_refreshed_after_saving(django_assert_num_queries):
    SiteSettings(phone="1").save()
    with django_assert_num_queries(1):
        assert SiteSettings.load().phone == "1"
        assert SiteSettings.load().phone == "1"

    SiteSettings(phone="2").save()
    assert SiteSettings.load().phone == "2"

    SiteSettings.objects.all().delete()
    assert SiteSettings.load().phone == ""


def test_old_values_cached_before_the_commit_are_dropped(django_capture_on_commit_callbacks):
    with django_capture_on_commit_callbacks(execute=True):
        SiteSettings(phone="new").save()
        # Another request caches the old row before this transaction ends.
        cache.set(SiteSettings.CACHE_KEY, SiteSettings(phone="old"))
    assert SiteSettings.load().phone == "new"


def test_texts_follow_the_language_and_fall_back_to_persian():
    SiteSettings(tagline_fa="fa text", tagline_en="en text", intro_fa="fa only").save()
    site_settings = SiteSettings.load()
    with translation.override("en"):
        assert site_settings.tagline == "en text"
        assert site_settings.intro == "fa only"
        assert site_settings.display_name == "Fateme Ebrahimipur"
    with translation.override("fa"):
        assert site_settings.tagline == "fa text"
        assert site_settings.display_name == fa("Fateme Ebrahimipur")


@pytest.fixture
def fateme(client):
    user = get_user_model().objects.create_superuser("fateme", password="test")  # noqa: S106
    client.force_login(user)
    return client


def test_admin_opens_the_form_directly(fateme):
    list_url = reverse("admin:core_sitesettings_changelist")
    add_url = reverse("admin:core_sitesettings_add")
    assert fateme.get(list_url).url == add_url
    page = fateme.get(add_url).content.decode()
    assert fa("site settings") in page
    assert "//ajax.googleapis.com" not in page

    response = fateme.post(
        add_url,
        {
            "site_name_en": "Fateme",
            "show_resume": "on",
            "telegram_url": "example.com/a",
            "podcast_category": "Education",
        },
    )
    assert response.status_code == 302
    saved = SiteSettings.objects.get()
    assert (saved.pk, saved.site_name_en, saved.show_resume) == (1, "Fateme", True)
    assert saved.telegram_url == "https://example.com/a"

    change_url = reverse("admin:core_sitesettings_change", args=[1])
    assert fateme.get(list_url).url == change_url
    assert fateme.get(change_url).status_code == 200


def test_admin_cannot_delete_or_add_a_second_row(fateme):
    SiteSettings().save()
    assert fateme.get(reverse("admin:core_sitesettings_add")).status_code == 403
    assert fateme.get(reverse("admin:core_sitesettings_delete", args=[1])).status_code == 403


def test_admin_has_the_two_emails_next_to_each_other(fateme):
    page = fateme.get(reverse("admin:core_sitesettings_add")).content.decode()
    names = re.findall(r'<input[^>]* name="(\w+)"', page)
    assert names.index("message_email") == names.index("email") + 1
    for text in ["public email", "email for receiving messages"]:
        assert fa(text) in page

    fateme.post(
        reverse("admin:core_sitesettings_add"),
        {
            "email": "public@example.com",
            "message_email": "private@example.com",
            "podcast_category": "Education",
        },
    )
    saved = SiteSettings.objects.get()
    assert (saved.email, saved.message_email) == ("public@example.com", "private@example.com")


@pytest.mark.parametrize("language", ["fa", "en"])
def test_address_for_receiving_messages_is_never_on_the_site(client, language):
    SiteSettings(message_email="private@example.com", show_contact=True, show_resume=True).save()
    for path in ["", "contact/", "resume/"]:
        response = client.get(f"/{language}/{path}")
        assert response.status_code == 200
        assert "private@example.com" not in response.content.decode()
