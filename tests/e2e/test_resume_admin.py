import pytest
from playwright.sync_api import expect

from resume.models import Skill
from resume.tests.factories import FACTORIES, SkillFactory

pytestmark = pytest.mark.e2e


def test_dragging_a_row_and_saving_changes_the_order(admin_page, live_server, assert_no_green):
    page = admin_page
    for name in ["یک", "دو", "سه"]:
        SkillFactory(name_fa=name)
    page.goto(f"{live_server.url}/admin/resume/skill/", wait_until="networkidle")
    # The numbers are only for the form.
    expect(page.locator("input[name=form-0-order]")).to_be_hidden()
    expect(page.locator("th.column-order")).to_be_hidden()

    handles = page.locator("td[x-sort\\:handle]")
    expect(handles).to_have_count(3)
    start, end = handles.nth(2).bounding_box(), handles.nth(0).bounding_box()
    page.mouse.move(start["x"] + start["width"] / 2, start["y"] + start["height"] / 2)
    page.mouse.down()
    links = page.locator("#result_list th a")
    # Over the second row first, and then over the first one, as a hand does it.
    for height, names in [(1.2, ["یک", "سه", "دو"]), (0.2, ["سه", "یک", "دو"])]:
        x, y = end["x"] + end["width"] / 2, end["y"] + end["height"] * height
        page.mouse.move(x, y, steps=8)
        # A row that still slides to its new place ignores the mouse, so the hand keeps moving.
        for step in range(50):
            if links.all_inner_texts() == names:
                break
            page.mouse.move(x + step % 2, y)
            page.wait_for_timeout(100)
        expect(links).to_have_text(names)
    page.mouse.up()
    expect(links).to_have_text(["سه", "یک", "دو"])
    assert list(Skill.objects.values_list("name_fa", flat=True)) == ["یک", "دو", "سه"]

    page.locator("[name=_save]").click()
    page.wait_for_load_state("networkidle")
    expect(links).to_have_text(["سه", "یک", "دو"])
    assert list(Skill.objects.values_list("name_fa", flat=True)) == ["سه", "یک", "دو"]
    assert_no_green(page)


def test_resume_pages_use_no_green_and_no_other_site(admin_page, live_server, assert_no_green):
    page = admin_page
    paths = ["resumeprofile/add/"]
    for factory in FACTORIES:
        item = factory()
        name = item._meta.model_name
        paths += [f"{name}/", f"{name}/{item.pk}/change/"]
    for path in paths:
        page.goto(f"{live_server.url}/admin/resume/{path}", wait_until="networkidle")
        assert_no_green(page)
