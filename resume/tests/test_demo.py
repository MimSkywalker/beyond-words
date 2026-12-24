import re
import sys
from io import StringIO
from types import SimpleNamespace
from unittest import mock

import pytest
from django.core.exceptions import ValidationError
from django.core.management import call_command
from django.template import TemplateSyntaxError
from playwright.sync_api import Error

from core.models import SiteSettings
from core.validators import validate_pdf
from resume import demo, demo_pdf
from resume.models import Award, Education, Experience, ResumeProfile, Skill, Talk

from .factories import FACTORIES, PDF, AwardFactory, pdf_file

pytestmark = pytest.mark.django_db

PERSIAN = re.compile(r"[\u0600-\u06FF]")
MODELS = list(demo.ITEMS)


@pytest.fixture(autouse=True)
def printed(monkeypatch):
    """Print nothing real, which is slow, and record the pages."""
    pages = {}

    def print_pages(new_pages):
        pages.update(new_pages)
        return dict.fromkeys(new_pages, PDF)

    monkeypatch.setattr(demo_pdf, "print_pages", print_pages)
    return pages


@pytest.fixture
def seed_demo(settings, django_capture_on_commit_callbacks):
    settings.DEBUG = True

    def run(*args):
        output = StringIO()
        with django_capture_on_commit_callbacks(execute=True):
            call_command("seed_demo", "--only=resume", *args, stdout=output)
        return output.getvalue()

    return run


@pytest.fixture
def saved_files(settings):
    folder = settings.MEDIA_ROOT / "resume"
    return lambda: sorted(path.name for path in folder.glob("*"))


DEMO_FILES = ["demo-resume-en.pdf", "demo-resume-fa.pdf"]


def everything():
    """Return all rows of the app, without the keys, which are new after a reset."""
    rows = [list(model.objects.values()) for model in MODELS]
    for row in (row for items in rows for row in items):
        del row["id"]
    return rows, list(ResumeProfile.objects.values())


def test_numbers_of_items_are_those_of_the_design(seed_demo):
    seed_demo()
    assert [model.objects.count() for model in MODELS] == [2, 3, 3, 11, 2, 3]
    assert Skill.objects.filter(kind=Skill.Kind.LANGUAGE).count() == 3


def test_every_special_case_is_there(seed_demo):
    seed_demo()
    statuses = [item.english_status for model in MODELS for item in model.objects.all()]
    assert {statuses.count(status) > 0 for status in ["shown", "incomplete", "hidden"]} == {True}
    for model in (Education, Experience):
        assert model.objects.filter(end_year_jalali=None).count() == 1
    assert Talk.objects.filter(month_jalali=None).count() == 1
    assert Talk.objects.filter(month_jalali=10, month_gregorian=1).count() == 1


def test_every_item_could_be_saved_in_the_admin(seed_demo):
    seed_demo()
    for model in MODELS:
        assert [item.order for item in model.objects.all()] == list(range(model.objects.count()))
        for item in model.objects.all():
            item.full_clean()
    ResumeProfile.load().full_clean()


def test_everything_is_clearly_invented():
    places = ["university", "institution", "place", "awarding_body", "event"]
    for values in [values for items in demo.ITEMS.values() for values in items]:
        for name in places:
            if f"{name}_fa" in values and values[f"{name}_fa"] != "کارگاه عمومی":
                assert "نمونه" in values[f"{name}_fa"]
                assert "Sample" in values.get(f"{name}_en", "Sample")
        assert values.get("url", "https://example.com/").startswith("https://example.com/")
    assert "ساختگی" in demo.INTRO["intro_fa"]
    assert "invented" in demo.INTRO["intro_en"]


def test_pages_show_the_demo_data(seed_demo, client):
    SiteSettings(show_resume=True).save()
    assert seed_demo() == "resume: done\n"
    persian = client.get("/fa/resume/").content.decode()
    english = client.get("/en/resume/").content.decode()
    for page in (persian, english):
        assert page.count("<section") == 6
    main = re.search("<main.*</main>", english, re.DOTALL)[0]
    assert not PERSIAN.search(main)
    assert "/media/resume/demo-resume-fa.pdf" in persian
    assert "/media/resume/demo-resume-en.pdf" in english


# The switch of the section is never touched


def test_seeding_does_not_turn_the_page_on_but_says_so(seed_demo):
    SiteSettings(show_resume=False, phone="1").save()
    before = SiteSettings.objects.values().get()
    for args in [[], ["--reset"]]:
        assert "show the résumé" in seed_demo(*args)
        assert SiteSettings.objects.values().get() == before


# Running again


def test_running_again_changes_nothing(seed_demo, saved_files, printed):
    seed_demo()
    before = everything()
    printed.clear()
    seed_demo()
    assert everything() == before
    assert printed == {}
    seed_demo("--reset")
    assert everything() == before
    assert set(printed) == {"fa", "en"}
    assert saved_files() == DEMO_FILES


def test_files_of_an_old_database_are_replaced(seed_demo, saved_files):
    seed_demo()
    ResumeProfile.objects.all().delete()
    seed_demo()
    assert saved_files() == DEMO_FILES


# What a person entered is never deleted


@pytest.mark.parametrize("factory", FACTORIES)
def test_reset_keeps_real_items(seed_demo, factory):
    model = factory._meta.model
    seed_demo()
    number = model.objects.count()
    real = factory()
    before = model.objects.filter(pk=real.pk).values().get()
    seed_demo("--reset")
    assert model.objects.filter(pk=real.pk).values().get() == before
    assert model.objects.count() == number + 1


def another_value(field, value):
    if field.choices:
        return next(choice for choice, _label in field.choices if choice != value)
    return 7 if field.get_internal_type() == "PositiveSmallIntegerField" else "changed"


@pytest.mark.parametrize("model", MODELS)
def test_reset_keeps_an_item_with_any_edited_field(model):
    demo.seed_items()
    edited = []
    for name in demo.content_of(model()):
        item = model(**demo.ITEMS[model][0])
        setattr(item, name, another_value(model._meta.get_field(name), getattr(item, name)))
        item.save()
        edited.append(item)
    assert len(edited) > 3
    before = list(model.objects.filter(pk__in=[item.pk for item in edited]).values())
    demo.reset_items()
    assert list(model.objects.values()) == before
    assert not any(other.objects.exists() for other in MODELS if other is not model)


def test_edited_demo_item_is_not_added_a_second_time(seed_demo):
    seed_demo()
    Award.objects.filter(order=0).update(year_jalali=1403, year_gregorian=2024)
    before = everything()
    seed_demo()
    assert everything() == before


def test_moved_demo_item_is_still_demo(seed_demo):
    seed_demo()
    before = everything()
    Award.objects.filter(order=0).update(order=9)
    # A form stores an empty text in another way than the seed.
    award = Award.objects.get(order=1)
    award.title_en = ""
    award.save()
    seed_demo("--reset")
    assert Award.objects.count() == 2
    assert everything() == before


def test_reset_keeps_a_real_pdf_with_the_name_of_the_demo(seed_demo, saved_files):
    real = PDF + b"% real\n"
    ResumeProfile(pdf_fa=pdf_file("demo-resume-fa.pdf", real)).save()
    for args in [[], ["--reset"], ["--reset"]]:
        assert "skipped" in seed_demo(*args)
        profile = ResumeProfile.load()
        assert profile.pdf_fa.name == "resume/demo-resume-fa.pdf"
        assert profile.pdf_fa.read() == real
        assert not profile.pdf_en
        assert saved_files() == ["demo-resume-fa.pdf"]


def test_real_file_that_no_row_uses_is_kept_too(seed_demo, settings, saved_files):
    path = settings.MEDIA_ROOT / "resume/demo-resume-fa.pdf"
    path.parent.mkdir(parents=True)
    path.write_bytes(PDF)
    seed_demo("--reset")
    assert path.read_bytes() == PDF
    assert len(saved_files()) == 3


def test_reset_removes_the_demo_beside_a_real_pdf(
    seed_demo, saved_files, django_capture_on_commit_callbacks
):
    seed_demo()
    profile = ResumeProfile.load()
    with django_capture_on_commit_callbacks(execute=True):
        profile.pdf_fa = pdf_file("real.pdf")
        profile.save()
    assert saved_files() == ["demo-resume-en.pdf", "real.pdf"]
    assert "skipped" in seed_demo("--reset")
    profile = ResumeProfile.load()
    assert profile.pdf_fa.name == "resume/real.pdf"
    assert (profile.pdf_en, profile.intro_fa, profile.intro_en) == ("", "", "")
    assert saved_files() == ["real.pdf"]


def test_reset_keeps_a_real_intro(seed_demo, saved_files):
    ResumeProfile(intro_fa="متن واقعی").save()
    assert "skipped" in seed_demo()
    assert "skipped" in seed_demo("--reset")
    assert ResumeProfile.load().intro_fa == "متن واقعی"
    assert saved_files() == []


def test_failure_leaves_everything_as_it_was(seed_demo, saved_files, monkeypatch):
    AwardFactory()
    seed_demo()
    before = everything()

    def fail(pages):
        raise RuntimeError

    monkeypatch.setattr(demo_pdf, "print_pages", fail)
    with pytest.raises(RuntimeError):
        seed_demo("--reset")
    assert everything() == before
    assert saved_files() == DEMO_FILES


# The PDF files


@pytest.fixture
def real_print_pages(monkeypatch, printed):
    monkeypatch.undo()
    return demo_pdf.print_pages


@pytest.fixture
def broken_browser(monkeypatch):
    def fail(pages):
        raise demo_pdf.PdfPrinterFailed("the real message")

    return lambda: monkeypatch.setattr(demo_pdf, "print_pages", fail)


def test_everything_else_is_seeded_without_a_browser(seed_demo, saved_files, broken_browser):
    broken_browser()
    for args in [[], ["--reset"]]:
        assert "PDF files are skipped, because the browser failed: the real" in seed_demo(*args)
        profile = ResumeProfile.load()
        assert (profile.intro_fa, bool(profile.pdf_fa)) == (demo.INTRO["intro_fa"], False)
        assert [model.objects.count() for model in MODELS] == [2, 3, 3, 11, 2, 3]
        assert saved_files() == []


def test_later_run_with_a_browser_adds_the_files(seed_demo, saved_files):
    ResumeProfile(**demo.INTRO).save()
    seed_demo()
    assert saved_files() == DEMO_FILES


def test_reset_without_a_browser_keeps_the_old_files(
    seed_demo, saved_files, broken_browser, settings
):
    seed_demo()
    before = everything()
    paths = [settings.MEDIA_ROOT / "resume" / name for name in DEMO_FILES]
    old = [(path.read_bytes(), path.stat().st_mtime_ns) for path in paths]
    broken_browser()
    assert "skipped" in seed_demo("--reset")
    assert everything() == before
    assert saved_files() == DEMO_FILES
    assert [(path.read_bytes(), path.stat().st_mtime_ns) for path in paths] == old


def test_reset_prints_the_files_again(seed_demo, saved_files, monkeypatch):
    seed_demo()
    new = PDF + b"% new\n"
    monkeypatch.setattr(demo_pdf, "print_pages", lambda pages: dict.fromkeys(pages, new))
    seed_demo("--reset")
    assert ResumeProfile.load().pdf_fa.read() == new + demo_pdf.MARKER
    assert saved_files() == DEMO_FILES


def test_missing_playwright_has_a_clear_message(real_print_pages, monkeypatch):
    monkeypatch.setitem(sys.modules, "playwright.sync_api", None)
    with pytest.raises(demo_pdf.PdfPrinterFailed, match="not installed"):
        real_print_pages({})


@pytest.fixture
def fake_playwright(monkeypatch, real_print_pages):
    fake = mock.MagicMock()
    monkeypatch.setattr("playwright.sync_api.sync_playwright", fake)
    playwright = fake.return_value.start.return_value
    page = playwright.chromium.launch.return_value.new_page.return_value
    page.evaluate.return_value = []
    page.pdf.return_value = PDF
    return SimpleNamespace(
        start=fake.return_value.start,
        launch=playwright.chromium.launch,
        set_content=page.set_content,
        pdf=page.pdf,
        evaluate=page.evaluate,
        stop=playwright.stop,
    )


@pytest.mark.parametrize(
    ("step", "error"),
    [
        ("start", Exception("The driver\n  stopped")),
        ("start", OSError("The driver\n  stopped")),
        ("launch", Error("\u2554\u2550\u2557\n\u2551 The driver stopped \u2551")),
        ("set_content", Error("The driver stopped")),
        ("pdf", Error("The driver stopped")),
    ],
)
def test_problem_of_the_browser_has_its_real_message(fake_playwright, step, error):
    getattr(fake_playwright, step).side_effect = error
    with pytest.raises(demo_pdf.PdfPrinterFailed, match="^The driver stopped$"):
        demo_pdf.print_pages({"fa": "", "en": ""})
    assert fake_playwright.stop.called == (step != "start")


# Our own bugs are never hidden behind the note about the browser


def test_bug_while_the_browser_is_used_is_not_hidden(fake_playwright):
    fake_playwright.set_content.side_effect = TypeError
    with pytest.raises(TypeError):
        demo_pdf.print_pages({"fa": None})
    assert fake_playwright.stop.called


def test_damaged_font_is_not_hidden(fake_playwright):
    fake_playwright.evaluate.return_value = ["Shabnam"]
    with pytest.raises(ValueError, match="Shabnam"):
        demo_pdf.print_pages({"fa": ""})


def test_bug_in_the_template_is_not_hidden(seed_demo, monkeypatch, tmp_path):
    template = tmp_path / "broken.html"
    template.write_text("{% no_such_tag %}")
    monkeypatch.setattr(demo_pdf, "TEMPLATE", template)
    with pytest.raises(TemplateSyntaxError):
        seed_demo()


def test_missing_font_is_not_hidden(seed_demo, monkeypatch):
    monkeypatch.setitem(demo_pdf.FONTS, "shabnam", "no/such/font.woff2")
    with pytest.raises(FileNotFoundError):
        seed_demo()


def test_bug_in_the_data_is_not_hidden(seed_demo, monkeypatch):
    monkeypatch.delitem(demo.INTRO, "intro_en")
    with pytest.raises(KeyError):
        seed_demo()


def test_marked_file_is_still_a_valid_pdf(seed_demo):
    seed_demo()
    for language in ["fa", "en"]:
        file = getattr(ResumeProfile.load(), f"pdf_{language}")
        assert demo_pdf.is_demo_pdf(file)
        file.open()
        try:
            validate_pdf(pdf_file("sample.pdf", file.read()))
        except ValidationError as error:
            pytest.fail(str(error))


def test_printed_pages(seed_demo, printed):
    SiteSettings(
        site_name_fa="نام نمونه", site_name_en="Sample Name", phone="123", email="a@b.co"
    ).save()
    # Only the demo items are printed, never what a person entered.
    AwardFactory(title_fa="جایزهٔ واقعی", title_en="Real Award")
    seed_demo("--reset")
    pages = {language: re.sub(r"base64,[^\"]+", "", page) for language, page in printed.items()}
    assert "<h1>نام نمونه</h1>" in pages["fa"]
    assert "<h1>Sample Name</h1>" in pages["en"]
    assert 'dir="rtl"' in pages["fa"]
    assert 'dir="ltr"' in pages["en"]
    assert 'content: "نمونه"' in pages["fa"]
    assert 'content: "Sample"' in pages["en"]
    assert not PERSIAN.search(pages["en"])
    assert "Best Research Poster" in pages["en"]
    palette = {"#BEC5CA", "#F6D9C8", "#F0803C", "#F8F7F4", "#444441", "#FFFFFF", "#E4E5E2"}
    for page in pages.values():
        assert page.count("<section") == 6
        assert set(re.findall(r"#[0-9A-Fa-f]{6}\b", page)) <= palette
        assert "opacity" not in page
        assert "http" not in page
        for secret in ["123", "a@b.co", "واقعی", "Real Award"]:
            assert secret not in page
