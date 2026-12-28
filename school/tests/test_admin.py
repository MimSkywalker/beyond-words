import re

import pytest
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile

from core.models import Author, SiteSettings, Topic
from resume.tests.factories import pdf_file
from school.models import Lesson
from tests.utils import fa

from .factories import LessonFactory, TopicFactory

pytestmark = pytest.mark.django_db

ADD_URL = "/admin/school/lesson/add/"
FILES, QUESTIONS = "attachments", "core-faqitem-content_type-object_id"


@pytest.fixture
def fateme(client):
    user = get_user_model().objects.create_superuser("fateme", password="test")  # noqa: S106
    client.force_login(user)
    return client


def rows(prefix, items, saved=0):
    """Return the form data of the rows under a lesson."""
    data = {f"{prefix}-TOTAL_FORMS": len(items), f"{prefix}-INITIAL_FORMS": saved}
    for number, item in enumerate(items):
        data |= {f"{prefix}-{number}-{name}": value for name, value in item.items()}
    return data


def lesson_data(**changes):
    return {
        "topic": TopicFactory().pk,
        "author": Author.get_default().pk,
        "status": "draft",
        "title_fa": "نحو",
        "title_en": "Syntax",
        "body_md_fa": "متن",
        **rows(FILES, []),
        **rows(QUESTIONS, []),
        **changes,
    }


def test_new_lesson_has_fateme_as_its_author_and_persian_labels(fateme):
    response = fateme.get(ADD_URL)
    assert response.context["adminform"].form.initial["author"] == Author.get_default()
    html = response.content.decode()
    names = [fa("files to download"), fa("frequently asked questions"), fa("question")]
    assert all(name.lower() in html.lower() for name in names)
    assert not re.search(r"\[(fa|en)\]", html)
    assert "۱۶۰۰ در ۸۱۶ پیکسل" in html


def test_lesson_is_saved_with_its_files_and_questions(fateme):
    data = lesson_data(
        **rows(FILES, [{"title_fa": "جزوه", "file": pdf_file()}]),
        **rows(
            QUESTIONS,
            [
                # No numbers, as when the rows were never dragged.
                {"question_fa": "یک؟", "answer_fa": "**بله** ![[missing.png]]", "order": ""},
                {"question_fa": "دو؟", "answer_fa": "نه", "order": ""},
            ],
        ),
    )
    response = fateme.post(ADD_URL, data, follow=True)
    lesson = Lesson.objects.get()
    assert lesson.slug == "syntax"
    assert [item.title_fa for item in lesson.attachments.all()] == ["جزوه"]
    assert [item.question_fa for item in lesson.questions.all()] == ["یک؟", "دو؟"]
    # A problem in an answer is shown like one in the text.
    assert any("missing.png" in str(message) for message in response.context["messages"])

    first, second = lesson.questions.all()
    saved = [
        {"id": first.pk, "question_fa": "یک؟", "answer_fa": "بله", "order": 2},
        {"id": second.pk, "question_fa": "دو؟", "answer_fa": "نه", "order": 1},
    ]
    data = lesson_data(slug="syntax", **rows(QUESTIONS, saved, saved=2))
    response = fateme.post(f"/admin/school/lesson/{lesson.pk}/change/", data)
    assert response.status_code == 302
    assert [item.question_fa for item in lesson.questions.all()] == ["دو؟", "یک؟"]


def test_only_a_pdf_can_be_added_to_a_lesson(fateme):
    file = SimpleUploadedFile("handout.pdf", b"not a pdf")
    response = fateme.post(
        ADD_URL, lesson_data(**rows(FILES, [{"title_fa": "جزوه", "file": file}]))
    )
    assert fa("This is not a PDF file.") in response.content.decode()
    assert not Lesson.objects.exists()


def test_publishing_a_lesson_turns_its_name_into_a_link(fateme, django_capture_on_commit_callbacks):
    SiteSettings(show_school=True).save()
    source = LessonFactory(body_md_fa="[[نحو]]")
    target = LessonFactory(title_fa="نحو", title_en="Syntax", slug="syntax", status="draft")
    data = lesson_data(slug="syntax", status="published", topic=target.topic_id)
    with django_capture_on_commit_callbacks(execute=True):
        response = fateme.post(f"/admin/school/lesson/{target.pk}/change/", data)
    assert response.status_code == 302
    source.refresh_from_db()
    assert 'href="/fa/school/lessons/syntax/"' in source.body_html_fa


def test_new_topic_gets_its_address_and_needs_both_names(fateme):
    url = "/admin/core/topic/add/"
    TopicFactory(name_en="Syntax")
    # The browser fills in the address from the English name.
    data = {"name_fa": "نحو", "name_en": "Syntax", "slug": "syntax"}
    assert fateme.post(url, data).status_code == 302
    assert Topic.objects.last().slug == "syntax-2"
    errors = fateme.post(url, {"name_fa": "نحو"}).context["adminform"].form.errors
    assert set(errors) == {"name_en"}


def test_default_author_cannot_be_deleted(fateme):
    guest = Author(name_fa="نویسندهٔ مهمان", name_en="Guest Author")
    guest.save()
    assert fateme.get(f"/admin/core/author/{guest.pk}/delete/").status_code == 200
    url = f"/admin/core/author/{Author.get_default().pk}/"
    assert fateme.get(f"{url}change/").status_code == 200
    assert fateme.get(f"{url}delete/").status_code == 403
