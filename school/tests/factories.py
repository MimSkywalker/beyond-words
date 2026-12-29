from datetime import UTC, datetime, timedelta
from io import BytesIO

import factory
from django.core.files.base import ContentFile
from PIL import Image

from core.models import Author, FAQItem, Topic
from school.models import Episode, Lesson


def default_author():
    """Return Fateme. The browser tests empty all tables, so she can be missing."""
    return Author.get_default() or Author.objects.create(
        name_fa="فاطمه ابراهیمی\u200cپور", name_en="Fateme Ebrahimipur", is_default=True
    )


def image_file(size=(800, 408), file_format="PNG"):
    file = BytesIO()
    Image.new("RGB", size, "#bec5ca").save(file, file_format)
    return ContentFile(file.getvalue(), name=f"cover.{file_format.lower()}")


class TopicFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Topic

    name_fa = factory.Sequence(lambda number: f"موضوع {number}")
    name_en = factory.Sequence(lambda number: f"Topic {number}")


class LessonFactory(factory.django.DjangoModelFactory):
    """A published lesson that is written in Persian only."""

    class Meta:
        model = Lesson

    topic = factory.SubFactory(TopicFactory)
    author = factory.LazyFunction(default_author)
    title_fa = factory.Sequence(lambda number: f"مطلب {number}")
    title_en = factory.Sequence(lambda number: f"Lesson {number}")
    body_md_fa = "متن فارسی"
    status = Lesson.Status.PUBLISHED
    published_at = datetime(2026, 12, 9, 12, tzinfo=UTC)

    class Params:
        translated = factory.Trait(show_in_english=True, body_md_en="English text")


class EpisodeFactory(factory.django.DjangoModelFactory):
    """A published episode that is written in Persian only."""

    class Meta:
        model = Episode

    number = factory.Sequence(lambda number: number + 1)
    title_fa = factory.Sequence(lambda number: f"عنوان {number}")
    title_en = factory.Sequence(lambda number: f"Episode title {number}")
    body_md_fa = "متن فارسی"
    audio_url = factory.Sequence(lambda number: f"https://audio.example.com/{number}.mp3")
    duration = timedelta(minutes=24, seconds=10)
    file_size = 23_200_000
    status = Episode.Status.PUBLISHED
    published_at = datetime(2026, 12, 7, 12, tzinfo=UTC)

    class Params:
        translated = factory.Trait(show_in_english=True, body_md_en="English text")


class FAQFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = FAQItem

    question_fa = factory.Sequence(lambda number: f"پرسش {number}")
    answer_fa = "پاسخ"

    class Params:
        translated = factory.Trait(question_en="Question", answer_en="Answer")
