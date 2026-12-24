import pytest
from django.core.exceptions import ValidationError
from django.db import DatabaseError, connection, transaction
from django.utils import translation

from core.validators import MAX_PDF_MEGABYTES
from resume.models import ResumeProfile

from .factories import PDF, pdf_file

pytestmark = pytest.mark.django_db


@pytest.fixture
def saved_files(settings):
    """Return the names of the files on the disk."""
    folder = settings.MEDIA_ROOT / "resume"
    return lambda: sorted(path.name for path in folder.glob("*"))


@pytest.fixture
def commit(django_capture_on_commit_callbacks):
    """Run what waits for the end of the transaction, which never ends inside a test."""
    return lambda: django_capture_on_commit_callbacks(execute=True)


@pytest.fixture
def profile():
    profile = ResumeProfile(pdf_fa=pdf_file("old-fa.pdf"), pdf_en=pdf_file("old-en.pdf"))
    profile.save()
    return profile


def test_there_is_only_one_row():
    assert ResumeProfile.load().pk == 1
    assert not ResumeProfile.objects.exists()
    ResumeProfile(intro_fa="یک").save()
    ResumeProfile(intro_fa="دو").save()
    assert ResumeProfile.objects.get().intro_fa == ResumeProfile.load().intro_fa == "دو"


def test_english_intro_never_falls_back_to_persian():
    with translation.override("en"):
        assert ResumeProfile(intro_fa="متن").intro == ""


@pytest.mark.parametrize(
    ("files", "persian_page", "english_page"),
    [
        ([], None, None),
        (["fa"], "fa", "fa"),
        (["en"], None, "en"),
        (["fa", "en"], "fa", "en"),
    ],
)
def test_file_for_each_page(files, persian_page, english_page):
    profile = ResumeProfile(**{f"pdf_{language}": f"resume/{language}.pdf" for language in files})
    for page, language in [("fa", persian_page), ("en", english_page)]:
        offer = profile.pdf_for(page)
        assert (offer and (offer[0].name, offer[1])) == (
            language and (f"resume/{language}.pdf", language)
        )


# Which files are accepted


def errors_of(**files):
    try:
        ResumeProfile(id=1, **files).full_clean()
    except ValidationError as error:
        return {name: [item.code for item in items] for name, items in error.error_dict.items()}
    return {}


def test_real_pdf_is_accepted():
    assert errors_of(pdf_fa=pdf_file(), pdf_en=pdf_file("CV.PDF")) == {}
    # Some programs write more after the end mark.
    assert errors_of(pdf_fa=pdf_file(content=PDF + b"\0" * 500)) == {}


@pytest.mark.parametrize(
    ("name", "content", "code"),
    [
        ("resume.pdf", b"", "not_pdf"),
        ("resume.pdf", b"PK\x03\x04 a Word file %%EOF", "not_pdf"),
        ("resume.pdf", b"<html>%PDF-1.4 %%EOF</html>", "not_pdf"),
        ("resume.docx", PDF, "not_pdf"),
        ("resume.html", PDF, "not_pdf"),
        ("resume.pdf", PDF[:-8], "incomplete"),
        ("resume.pdf", PDF + b"\0" * 2000, "incomplete"),
    ],
)
@pytest.mark.parametrize("field", ["pdf_fa", "pdf_en"])
def test_other_files_are_refused(field, name, content, code):
    assert errors_of(**{field: pdf_file(name, content)}) == {field: [code]}


def test_size_limit():
    limit = MAX_PDF_MEGABYTES * 1024 * 1024
    assert limit == 5 * 1024 * 1024
    filling = b"\0" * (limit - len(PDF))
    largest = b"%PDF-1.4\n" + filling + PDF[9:]
    assert len(largest) == limit
    assert errors_of(pdf_fa=pdf_file(content=largest)) == {}
    assert errors_of(pdf_fa=pdf_file(content=largest + b"\n")) == {"pdf_fa": ["too_large"]}


def test_saved_file_that_is_gone_does_not_break_the_form(profile):
    profile.pdf_fa.storage.delete(profile.pdf_fa.name)
    ResumeProfile.load().full_clean()


# Deleting old files


def test_replaced_file_is_deleted_after_the_commit(profile, saved_files, commit):
    with commit():
        profile.pdf_fa = pdf_file("new.pdf")
        profile.save()
        assert saved_files() == ["new.pdf", "old-en.pdf", "old-fa.pdf"]
    assert saved_files() == ["new.pdf", "old-en.pdf"]


def test_file_with_the_same_name_replaces_the_old_one(profile, saved_files, commit):
    with commit():
        profile.pdf_fa = pdf_file("old-fa.pdf")
        profile.save()
    assert ResumeProfile.load().pdf_fa.name != "resume/old-fa.pdf"
    assert len(saved_files()) == 2
    assert ResumeProfile.load().pdf_fa.read() == PDF


def test_cleared_file_is_deleted_after_the_commit(profile, saved_files, commit):
    with commit():
        profile.pdf_en = ""
        profile.save()
        assert "old-en.pdf" in saved_files()
    assert saved_files() == ["old-fa.pdf"]


def test_saving_other_changes_keeps_the_files(profile, saved_files, commit):
    with commit():
        profile.intro_fa = "متن"
        profile.save()
    assert saved_files() == ["old-en.pdf", "old-fa.pdf"]


def test_file_that_the_other_field_uses_is_kept_until_the_last_use(profile, saved_files, commit):
    with commit():
        profile.pdf_en = profile.pdf_fa.name
        profile.save()
    assert saved_files() == ["old-fa.pdf"]
    with commit():
        profile.pdf_fa = ""
        profile.save()
    assert saved_files() == ["old-fa.pdf"]
    assert ResumeProfile.load().pdf_en.read() == PDF
    with commit():
        profile.pdf_en = ""
        profile.save()
    assert saved_files() == []


def test_failed_save_keeps_every_file(profile, saved_files, commit):
    with commit(), pytest.raises(DatabaseError), transaction.atomic():
        profile.pdf_fa = ""
        # The column is a text of at most 100 characters.
        profile.pdf_en.name = "x" * 200
        profile.save()
    assert saved_files() == ["old-en.pdf", "old-fa.pdf"]
    assert ResumeProfile.load().pdf_fa.read() == PDF


def test_save_that_is_rolled_back_later_keeps_every_file(profile, saved_files, commit):
    with commit(), pytest.raises(RuntimeError), transaction.atomic():
        profile.pdf_fa = ""
        profile.save()
        raise RuntimeError
    assert saved_files() == ["old-en.pdf", "old-fa.pdf"]
    assert ResumeProfile.load().pdf_fa


@pytest.mark.django_db(transaction=True)
def test_deleting_works_with_a_real_commit(saved_files):
    ResumeProfile(pdf_fa=pdf_file("old.pdf")).save()
    ResumeProfile(pdf_fa=pdf_file("new.pdf")).save()
    assert not connection.in_atomic_block
    assert saved_files() == ["new.pdf"]


@pytest.mark.django_db(transaction=True)
def test_problem_with_the_old_file_does_not_break_the_save(profile, monkeypatch):
    def fail(name):
        raise PermissionError

    monkeypatch.setattr(profile.pdf_fa.storage, "delete", fail)
    profile.pdf_fa = pdf_file("new.pdf")
    profile.save()
    assert ResumeProfile.load().pdf_fa.name == "resume/new.pdf"
