import re
from pathlib import Path

import pytest

from resume.tests.factories import PDF
from school.models import Lesson
from school.tests.factories import TopicFactory, default_author
from tests.utils import fa

pytestmark = pytest.mark.e2e


def test_rows_for_files_and_questions_can_be_added(admin_page, live_server):
    default_author()
    TopicFactory(name_fa="نحو")
    page = admin_page
    page.set_viewport_size({"width": 1280, "height": 900})
    page.goto(f"{live_server.url}/admin/school/lesson/add/", wait_until="networkidle")
    page.select_option("[name=topic]", label="نحو")

    def open_tab(name):
        page.locator("nav a", has_text=re.compile(rf"^\s*{fa(name)}\s*$")).click()

    open_tab("Persian")
    page.fill("[name=title_fa]", "سازه")
    open_tab("English")
    page.fill("[name=title_en]", "Constituent")
    questions = "core-faqitem-content_type-object_id"
    page.locator("#tabs-items a[href*=faqitem]").click()
    for number, question in enumerate(["یک؟", "دو؟"]):
        page.locator(".add-row:visible").click()
        page.fill(f"[name={questions}-{number}-question_fa]", question)
        page.fill(f"[name={questions}-{number}-answer_fa]", "پاسخ")
    page.locator("#tabs-items a[href='#attachments']").click()
    # Not simply the visible one: for a moment, that is still the button of the questions.
    page.locator("#attachments-group .add-row").click()
    page.fill("[name=attachments-0-title_fa]", "جزوه")
    file = {"name": "handout.pdf", "mimeType": "application/pdf", "buffer": PDF}
    page.set_input_files("[name=attachments-0-file]", file)
    page.locator("[name=_save]").click()
    # The address keeps the part of the open tab.
    page.wait_for_url("**/admin/school/lesson/#*")
    lesson = Lesson.objects.get()
    assert [item.question_fa for item in lesson.questions.all()] == ["یک؟", "دو؟"]
    assert Path(lesson.attachments.get().file.name).suffix == ".pdf"
