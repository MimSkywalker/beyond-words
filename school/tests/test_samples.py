import pytest
from django.core.management import call_command
from PIL import Image

from core.models import MediaImage, SiteSettings, Topic
from school import demo
from school.models import Lesson

from .factories import LessonFactory

pytestmark = pytest.mark.django_db

FIRST, SECOND = "how-speech-sounds-are-made", "what-is-a-constituent"


def create_samples():
    call_command("create_sample_lessons")


@pytest.fixture
def seed_demo(settings):
    settings.DEBUG = True
    SiteSettings(show_school=True).save()

    def run(*args):
        call_command("seed_demo", "--only=school", *args)

    return run


def test_command_creates_two_drafts_with_every_feature_and_no_warning():
    create_samples()
    first, second = Lesson.objects.get(slug=FIRST), Lesson.objects.get(slug=SECOND)
    assert (first.status, second.status) == ("draft", "draft")
    assert (first.show_in_english, second.show_in_english) == (True, False)
    first.render_texts()
    assert first.text_warnings == []
    # Each diagram follows its language, and only the Persian text names the Persian lesson.
    assert "flowchart RL" in first.body_html_fa
    assert "flowchart LR" in first.body_html_en
    assert second.title_fa in first.body_html_fa
    assert second.title_en not in first.body_html_en
    for html in [first.body_html_fa, first.body_html_en]:
        signs = ["<h2", "<h3", "callout-tip", "callout-warning", "footnote", "<table", "<mark"]
        signs += ["math-block", 'class="ipa"', 'class="mermaid"', "persian-vowels", 'class="tag"']
        assert [sign for sign in signs if sign not in html] == []
        assert "---" not in html


def test_command_never_restores_or_overwrites():
    create_samples()
    Lesson.objects.get(slug=FIRST).delete()
    MediaImage.objects.all().delete()
    Lesson.objects.filter(slug=SECOND).update(title_fa="عنوان تازه")
    create_samples()
    assert [lesson.title_fa for lesson in Lesson.objects.all()] == ["عنوان تازه"]
    assert not MediaImage.objects.exists()


def test_command_leaves_a_lesson_and_a_picture_of_fateme_alone():
    LessonFactory(slug=FIRST, title_fa="مطلب خودم")
    own = {"image": "library/own.png", "width": 1, "height": 1, "caption_fa": "خودم"}
    MediaImage(name="persian-vowels.png", **own).save()
    create_samples()
    assert Lesson.objects.get(slug=FIRST).title_fa == "مطلب خودم"
    assert MediaImage.objects.get().caption_fa == "خودم"
    assert Lesson.objects.filter(slug=SECOND).exists()


def test_demo_has_what_the_pages_need(seed_demo):
    seed_demo()
    published = Lesson.objects.published()
    assert (Lesson.objects.count(), published.count()) == (12, 10)
    assert published.visible_in("en").count() == 6
    assert Topic.objects.filter(lessons__in=published).distinct().count() == 6
    assert published.filter(topic__slug="phonetics").count() == 4
    counts = [lesson.questions.count() for lesson in published]
    assert sorted(count for count in counts if count) == [3, 3, 3, 3, 3, 4]
    assert any(lesson.toc_fa == [] for lesson in published)
    first = Lesson.objects.get(slug=FIRST)
    assert f'href="/fa/school/lessons/{SECOND}/"' in first.body_html_fa
    assert Image.open(first.cover).size == demo.COVER_SIZE
    assert first.attachments.first().file.read(5) == b"%PDF-"


def test_demo_runs_again_without_copies_and_reset_keeps_changed_lessons(seed_demo, settings):
    seed_demo()
    Lesson.objects.filter(slug=SECOND).update(summary_fa="خلاصهٔ تازه")
    seed_demo()
    seed_demo("--reset")
    assert Lesson.objects.count() == 12
    assert Lesson.objects.get(slug=SECOND).summary_fa == "خلاصهٔ تازه"
    assert Topic.objects.count() == 6
    files = {folder: len(list((settings.MEDIA_ROOT / folder).iterdir())) for folder in ["covers"]}
    assert files == {"covers": len(demo.COVERS)}
