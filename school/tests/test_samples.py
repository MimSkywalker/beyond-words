import pytest
from django.core.management import call_command
from mutagen.mp3 import MPEGInfo
from PIL import Image

from core.models import MediaImage, SiteSettings, Topic
from school import demo
from school.models import Episode, Lesson

from .factories import EpisodeFactory, LessonFactory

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


def test_demo_podcast_has_what_the_pages_need(seed_demo, client, settings):
    seed_demo()
    episodes = Episode.objects.published()
    assert [episode.number for episode in episodes] == list(range(12, 0, -1))
    assert [episode.number for episode in episodes.visible_in("en")] == [12, 11, 10, 5, 1]
    assert all(episode.text_warnings == () for episode in episodes)
    assert {episode.cover_side for episode in episodes} == {1400}
    latest = episodes[0]
    assert latest.questions.count() == 3
    assert "callout-reading" in latest.body_html_fa
    assert 'href="/fa/school/lessons/metaphor-and-the-human-mind/"' in latest.body_html_fa
    assert 'href="/en/school/lessons/metaphor-and-the-human-mind/"' in latest.body_html_en

    audio = settings.MEDIA_ROOT / demo.AUDIO_NAME
    assert latest.audio_url == f"http://localhost:{settings.DEV_PORT}/media/{demo.AUDIO_NAME}"
    assert latest.file_size == audio.stat().st_size
    with audio.open("rb") as file:
        assert round(MPEGInfo(file).length) == demo.AUDIO_SECONDS
    assert SiteSettings.load().podcast_cover.width == 1400
    for path in ["/fa/school/", "/en/school/podcast/", "/podcast/feed.xml"]:
        assert client.get(path).status_code == 200


def test_demo_podcast_keeps_what_a_person_wrote(seed_demo, settings):
    SiteSettings(show_school=True, podcast_name_fa="نام خودم").save()
    EpisodeFactory(number=3, title_fa="قسمت خودم")
    seed_demo()
    assert SiteSettings.load().podcast_description_fa in (None, "")
    assert Episode.objects.get(number=3).title_fa == "قسمت خودم"
    assert Episode.objects.count() == 12

    changed = Episode.objects.get(number=5)
    changed.summary_fa = "خلاصهٔ تازه"
    changed.save()
    seed_demo("--reset")
    assert Episode.objects.get(number=5).summary_fa == "خلاصهٔ تازه"
    assert Episode.objects.get(number=3).title_fa == "قسمت خودم"
    assert SiteSettings.load().podcast_name_fa == "نام خودم"
    assert Episode.objects.count() == 12
    assert len(list((settings.MEDIA_ROOT / "podcast").iterdir())) == 1


def test_demo_audio_follows_the_port_and_changes_nothing_else(seed_demo, settings):
    settings.DEV_PORT = 8001
    seed_demo()
    real = EpisodeFactory(number=100, audio_url="https://audio.example.com/demo-silence.mp3")
    before = {item["id"]: item for item in Episode.objects.values()}
    settings.DEV_PORT = 8010
    seed_demo()
    after = {item["id"]: item for item in Episode.objects.values()}
    assert before.pop(real.pk) == after.pop(real.pk)
    assert len(after) == 12
    for key, item in after.items():
        assert item.pop("audio_url") == f"http://localhost:8010/media/{demo.AUDIO_NAME}"
        before[key].pop("audio_url")
        assert item == before[key]


def test_reset_empties_the_podcast_settings_of_the_demo(seed_demo):
    seed_demo()
    demo.reset()
    assert not any(getattr(SiteSettings.load(), name) for name in demo.podcast_fields())
    assert not Episode.objects.exists()
    assert not Topic.objects.exists()
