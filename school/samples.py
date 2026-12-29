"""Lessons that are kept as Markdown files in the style of Obsidian.

Each lesson is `<address>.fa.md`, with `<address>.en.md` next to it if it is translated. The lines
between the two `---` at the top hold the title, the topic and the summary.
"""

from pathlib import Path

from django.core.files.base import ContentFile

from core.models import MediaImage, Topic

from .models import Lesson

FOLDER = Path(__file__).parent / "sample_lessons"
# The second one links to the first one, so this one must exist before it.
SAMPLE_LESSONS = ["what-is-a-constituent", "how-speech-sounds-are-made"]
IMAGE_NAME = "persian-vowels.png"
IMAGE_TEXTS = {
    "caption_en": "The approximate place of the six simple vowels of Persian",
    "alt_en": "A vowel chart: /i/ and /u/ at the top, /e/ and /o/ in the middle, "
    "/æ/ and /ɒ/ at the bottom",
}


def read_file(path):
    """Return the lines at the top of a file as a dictionary, and the text under them."""
    _start, top, text = path.read_text(encoding="utf-8").split("---\n", 2)
    return dict(line.split(": ", 1) for line in top.splitlines()), text.strip()


def read_lesson(folder, slug):
    """Return the values of a lesson, and the two names of its topic."""
    top, text = read_file(folder / f"{slug}.fa.md")
    topic = {"name_fa": top["topic"], "name_en": top["topic_en"]}
    values = {
        "slug": slug,
        "title_fa": top["title"],
        "title_en": top["title_en"],
        "summary_fa": top["summary"],
        "body_md_fa": text,
    }
    english = folder / f"{slug}.en.md"
    if english.exists():
        top, text = read_file(english)
        values |= {"summary_en": top["summary"], "body_md_en": text, "show_in_english": True}
    return values, topic


def create_lesson(folder, slug, **fields):
    """Save the lesson of a file, or return None if its address is already used."""
    if Lesson.objects.filter(slug=slug).exists():
        return None
    values, topic_names = read_lesson(folder, slug)
    address = Topic.slug_from(topic_names["name_en"])
    topic = Topic.objects.filter(slug=address).first()
    if topic is None:
        topic = Topic(**topic_names)
        topic.save()
    lesson = Lesson(topic=topic, **values | fields)
    lesson.save()
    return lesson


def create_sample_image():
    """Add the picture of the first lesson, unless the library already has this name."""
    if MediaImage.objects.with_name(IMAGE_NAME) is None:
        top, _text = read_file(FOLDER / "persian-vowels.fa.md")
        image = MediaImage(name=IMAGE_NAME, **IMAGE_TEXTS, **top)
        image.image.save(IMAGE_NAME, ContentFile((FOLDER / IMAGE_NAME).read_bytes()))
