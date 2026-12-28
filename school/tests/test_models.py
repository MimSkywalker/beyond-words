from datetime import timedelta
from importlib import import_module

import pytest
from django.apps import apps
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.db.models import ProtectedError
from django.utils import timezone, translation

from core.models import Author, FAQItem, SiteSettings, Topic
from core.rerender import rerender_content
from core.validators import MAX_ATTACHMENT_MEGABYTES, validate_attachment
from resume.tests.factories import PDF, pdf_file
from school.models import Lesson, LessonAttachment

from .factories import FAQFactory, LessonFactory, TopicFactory

pytestmark = pytest.mark.django_db


def test_migration_makes_the_default_author_once():
    author = Author.objects.get()
    assert (author.name_fa, author.name_en) == ("فاطمه ابراهیمی\u200cپور", "Fateme Ebrahimipur")
    assert (author.slug, author.is_default) == ("fateme-ebrahimipur", True)
    # She fills in the rest herself.
    assert not any([author.role_fa, author.bio_fa, author.email, author.photo])
    with translation.override("fa"):
        assert author.initial == "ف"

    Author.objects.update(name_fa="نام تازه")
    import_module("core.migrations.0006_default_author").create_default_author(apps, None)
    assert Author.objects.get().name_fa == "نام تازه"


def test_lesson_without_an_author_gets_the_default_one():
    lesson = Lesson(title_fa="نحو", title_en="Syntax", topic=TopicFactory())
    lesson.save()
    assert lesson.author == Author.get_default()


def test_topic_gets_an_address_and_stays_while_it_has_lessons():
    topics = [TopicFactory(name_en="Cognitive Linguistics") for _ in range(2)]
    assert [topic.slug for topic in topics] == ["cognitive-linguistics", "cognitive-linguistics-2"]
    assert list(Topic.objects.all()) == topics
    LessonFactory(topic=topics[0])
    with pytest.raises(ProtectedError):
        topics[0].delete()


def test_answer_is_rendered_safely_and_its_links_are_updated():
    SiteSettings(show_school=True).save()
    lesson = LessonFactory()
    item = FAQFactory(item=lesson, answer_fa="**بله** [[نحو]] <script>x</script>")
    assert "<strong>بله</strong> نحو" in item.answer_html_fa
    assert "<script" not in item.answer_html_fa
    LessonFactory(title_fa="نحو", slug="syntax")
    rerender_content(only_with_links=True)
    item.refresh_from_db()
    assert '<a href="/fa/school/lessons/syntax/">نحو</a>' in item.answer_html_fa
    lesson.delete()
    assert not FAQItem.objects.exists()


@pytest.mark.parametrize(
    "hidden",
    [{"status": "draft"}, {"published_at": timezone.now() + timedelta(days=1)}],
    ids=["draft", "future"],
)
def test_link_to_a_hidden_lesson_is_plain_text_until_it_is_published(hidden):
    SiteSettings(show_school=True).save()
    target = LessonFactory(title_fa="سازه", title_en="Constituent", slug="b", **hidden)
    lesson = LessonFactory(translated=True, body_md_fa="[[سازه]]", body_md_en="[[Constituent]]")
    assert lesson.body_html_fa == "<p>سازه</p>\n"
    target.status, target.published_at = "published", timezone.now()
    target.save()
    rerender_content(only_with_links=True)
    lesson.refresh_from_db()
    assert lesson.body_html_fa == '<p><a href="/fa/school/lessons/b/">سازه</a></p>\n'
    # The target has no English text, so the English page has no link.
    assert lesson.body_html_en == "<p>Constituent</p>\n"


def test_attachment_keeps_its_size_and_old_files_are_deleted(django_capture_on_commit_callbacks):
    lesson = LessonFactory()
    attachment = LessonAttachment(lesson=lesson, title_fa="جزوه", file=pdf_file("a.pdf"))
    attachment.save()
    storage, old = attachment.file.storage, attachment.file.name
    assert attachment.size == len(PDF)

    with django_capture_on_commit_callbacks(execute=True):
        attachment.file = pdf_file("b.pdf", PDF + b"\n")
        attachment.save()
    attachment.refresh_from_db()
    assert attachment.size == len(PDF) + 1
    assert not storage.exists(old)

    with django_capture_on_commit_callbacks(execute=True):
        lesson.delete()
    assert not storage.exists(attachment.file.name)


def test_attachment_can_be_larger_than_the_resume_but_must_be_a_pdf():
    megabyte = 1024 * 1024
    validate_attachment(pdf_file(content=PDF.replace(b"sample", b"x" * 6 * megabyte)))
    with pytest.raises(ValidationError) as error:
        validate_attachment(
            pdf_file(content=PDF.replace(b"sample", b"x" * MAX_ATTACHMENT_MEGABYTES * megabyte))
        )
    assert error.value.code == "too_large"
    with pytest.raises(ValidationError):
        validate_attachment(SimpleUploadedFile("notes.docx", b"text"))
