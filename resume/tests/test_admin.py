import re

import pytest
from django.contrib.auth import get_user_model
from django.urls import reverse

from resume.models import Education, ResumeProfile, Skill, Talk
from tests.utils import fa

from .factories import (
    FACTORIES,
    EducationFactory,
    ExperienceFactory,
    SkillFactory,
    TalkFactory,
    pdf_file,
)

pytestmark = pytest.mark.django_db

PROFILE_URL = "/admin/resume/resumeprofile/"
MENU = [
    "introduction and PDF",
    "education",
    "certificates",
    "work and teaching",
    "skills and languages",
    "awards",
    "conferences and talks",
]


@pytest.fixture
def fateme(client):
    user = get_user_model().objects.create_superuser("fateme", password="test")  # noqa: S106
    client.force_login(user)
    return client


def admin_url(model, page, *args):
    return reverse(f"admin:resume_{model._meta.model_name}_{page}", args=args)


def get_text(html):
    return " ".join(re.sub(r"<[^>]+>", " ", html).split())


def rows(response):
    """Return the visible text of every row of a list."""
    html = response.content.decode()
    html = html.replace("drag_indicator", "")  # The name of the icon of the handle.
    return [get_text(row) for row in re.findall(r'<tr class="data-row.*?</tr>', html, re.DOTALL)]


def test_resume_is_in_the_menu_after_the_shared_part(fateme):
    groups = fateme.get("/admin/").context["sidebar_navigation"]
    assert groups[1]["title"] == fa("Résumé")
    assert [item["title"] for item in groups[1]["items"]] == [fa(name) for name in MENU]
    icons = [item["icon"] for item in groups[1]["items"]]
    assert len(set(icons)) == len(MENU)
    assert "article" not in icons


@pytest.mark.parametrize("factory", FACTORIES)
def test_pages_open_with_persian_labels_only(fateme, factory):
    item = factory()
    for url in [
        admin_url(item, "changelist"),
        admin_url(item, "add"),
        admin_url(item, "change", item.pk),
        admin_url(item, "history", item.pk),
        admin_url(item, "delete", item.pk),
    ]:
        assert fateme.get(url).status_code == 200, url

    form = fateme.get(admin_url(item, "add")).context["adminform"]
    texts = [str(name) for name, _options in form.fieldsets]
    texts += [str(options.get("description") or "") for _name, options in form.fieldsets]
    for field in form.form:
        texts += [str(field.label), str(field.help_text)]
        texts += [str(label) for _value, label in getattr(field.field, "choices", [])]
    # Two help texts name English examples.
    examples = re.compile(r"M\.A\.|Praat")
    assert [text for text in texts if re.search("[A-Za-z]", examples.sub("", text))] == []
    # Every field is in the form, except the order, which is set by dragging.
    names = {field.name for field in item._meta.fields if field.name not in ("id", "order")}
    assert set(form.form.fields) == {name for name in names if f"{name}_fa" not in names}


@pytest.mark.parametrize("factory", FACTORIES)
def test_list_shows_the_english_status(fateme, factory):
    name = factory._meta.model.required_texts[0]
    factory()
    factory(**{f"{name}_en": ""})
    optional = factory._meta.model.optional_texts
    if optional:
        factory(**{f"{optional[0]}_en": ""})
    shown = rows(fateme.get(admin_url(factory._meta.model, "changelist")))
    statuses = ["Shown", "Not shown", "Shown, but incomplete"][: len(shown)]
    assert len(shown) == (3 if optional else 2)
    assert all(row.endswith(fa(status)) for row, status in zip(shown, statuses, strict=True))


def test_list_shows_the_dates(fateme):
    EducationFactory(ongoing=True)
    [row] = rows(fateme.get(admin_url(Education, "changelist")))
    assert row.startswith("کارشناسی زبان‌شناسی دانشگاه نمونه ۱۴۰۰ تا اکنون")


def test_list_is_always_complete_and_in_its_order(fateme):
    for number in [2, 0, 1]:
        SkillFactory(name_fa=f"مهارت {number}", order=number)
    page = fateme.get(admin_url(Skill, "changelist"))
    assert [row.split()[1] for row in rows(page)] == ["0", "1", "2"]
    html = page.content.decode()
    assert 'data-ordering-field="order"' in html
    assert fa("To change the order, drag a row by the handle at its start, then press “Save”.") in (
        html
    )
    assert "?o=" not in html
    assert not page.context["cl"].has_filters
    assert not page.context["cl"].search_fields


def test_saving_the_list_stores_the_new_order(fateme):
    items = SkillFactory.create_batch(3)
    data = {"form-TOTAL_FORMS": 3, "form-INITIAL_FORMS": 3, "_save": "1"}
    for row, (item, order) in enumerate(zip(items, [2, 0, 1], strict=True)):
        data |= {f"form-{row}-id": item.pk, f"form-{row}-order": order}
    assert fateme.post(admin_url(Skill, "changelist"), data).status_code == 302
    assert list(Skill.objects.all()) == [items[1], items[2], items[0]]


EDUCATION = {
    "degree_fa": "کارشناسی",
    "field_of_study_fa": "زبان‌شناسی",
    "university_fa": "دانشگاه نمونه",
    "start_year_jalali": "۱۴۰۰",
    "start_year_gregorian": "۲۰۲۱",
}


def test_item_is_saved_without_english_and_with_persian_digits(fateme):
    response = fateme.post(admin_url(Education, "add"), EDUCATION)
    assert response.status_code == 302
    item = Education.objects.get()
    assert (item.start_year_jalali, item.start_year_gregorian) == (1400, 2021)
    assert (item.end_year_jalali, item.end_year_gregorian, item.order) == (None, None, 0)
    assert item.english_status == "hidden"


def errors_after(client, model, data):
    response = client.post(admin_url(model, "add"), data)
    assert response.status_code == 200
    assert not model.objects.exists()
    return response.context["adminform"].form.errors


def test_wrong_years_give_an_error_on_their_field(fateme):
    data = EDUCATION | {"start_year_gregorian": "2030"}
    assert list(errors_after(fateme, Education, data)) == ["start_year_gregorian"]
    assert list(errors_after(fateme, Education, EDUCATION | {"end_year_jalali": "1404"})) == [
        "end_year_gregorian"
    ]
    assert list(errors_after(fateme, Education, EDUCATION | {"start_year_jalali": "abc"})) == [
        "start_year_jalali"
    ]


def test_level_of_a_skill_is_a_persian_error_on_the_level(fateme):
    data = {"kind": "skill", "name_fa": "مهارت", "level": "basic"}
    assert errors_after(fateme, Skill, data) == {
        "level": ["فقط زبان‌ها سطح دارند. برای مهارت، این را خالی بگذارید."]
    }
    assert fateme.post(admin_url(Skill, "add"), data | {"kind": "language"}).status_code == 302

    form = fateme.get(admin_url(Skill, "add")).context["adminform"].form
    levels = [value for value, _label in form.fields["level"].choices]
    assert levels == ["", "reading", "basic", "intermediate", "advanced", "native"]


def test_months_of_a_talk_are_chosen_by_name(fateme):
    page = fateme.get(admin_url(Talk, "add")).content.decode()
    for name, months in {
        "month_jalali": ["فروردین", "دی", "اسفند"],
        "month_gregorian": ["ژانویه", "نوامبر", "دسامبر"],
    }.items():
        options = re.search(rf'<select name="{name}".*?</select>', page, re.DOTALL)[0]
        assert len(re.findall(r'<option value="\d+"', options)) == 12
        assert all(f">{month}<" in re.sub(r"\s*([<>])\s*", r"\1", options) for month in months)

    data = {
        "title_fa": "سخنرانی",
        "event_fa": "همایش",
        "year_jalali": "1405",
        "year_gregorian": "2026",
        "month_jalali": "10",
        "month_gregorian": "1",
        "url": "example.com/talk",
    }
    assert list(errors_after(fateme, Talk, data)) == ["month_gregorian"]
    assert fateme.post(admin_url(Talk, "add"), data | {"year_gregorian": "2027"}).status_code == 302
    assert Talk.objects.get().url == "https://example.com/talk"


def test_long_texts_and_items_of_every_kind_can_be_changed(fateme):
    item = ExperienceFactory()
    page = fateme.get(admin_url(item, "change", item.pk))
    data = {name: value for name, value in page.context["adminform"].form.initial.items() if value}
    data["description_fa"] = "متن بلند " * 100
    assert fateme.post(admin_url(item, "change", item.pk), data).status_code == 302
    item.refresh_from_db()
    assert item.description_fa == ("متن بلند " * 100).strip()
    assert item.order == 0


# The one row with the introduction and the files


def test_profile_opens_its_form_directly(fateme):
    assert fateme.get(PROFILE_URL).url == f"{PROFILE_URL}add/"
    ResumeProfile().save()
    assert fateme.get(PROFILE_URL).url == f"{PROFILE_URL}1/change/"
    assert fateme.get(f"{PROFILE_URL}add/").status_code == 403
    assert fateme.get(f"{PROFILE_URL}1/delete/").status_code == 403


def test_pdf_is_uploaded_replaced_and_cleared(fateme, settings, django_capture_on_commit_callbacks):
    folder = settings.MEDIA_ROOT / "resume"

    def files():
        return sorted(path.name for path in folder.iterdir())

    def post(page, **data):
        with django_capture_on_commit_callbacks(execute=True):
            return fateme.post(f"{PROFILE_URL}{page}/", data)

    assert post("add", intro_fa="متن", pdf_fa=pdf_file("one.pdf")).status_code == 302
    assert files() == ["one.pdf"]
    assert post("1/change", intro_fa="متن", pdf_fa=pdf_file("two.pdf")).status_code == 302
    assert files() == ["two.pdf"]

    # A refused file changes nothing.
    response = post("1/change", intro_fa="متن", pdf_fa=pdf_file("three.pdf", b"text"))
    assert response.context["adminform"].form.errors == {"pdf_fa": [fa("This is not a PDF file.")]}
    assert files() == ["two.pdf"]
    assert ResumeProfile.load().pdf_fa.name == "resume/two.pdf"

    assert post("1/change", **{"intro_fa": "متن", "pdf_fa-clear": "on"}).status_code == 302
    assert files() == []
    assert not ResumeProfile.load().pdf_fa


def test_talk_without_a_month_shows_only_the_year(fateme):
    TalkFactory()
    [row] = rows(fateme.get(admin_url(Talk, "changelist")))
    assert f"همایش نمونه ۱۴۰۴ {fa('Shown')}" in row
