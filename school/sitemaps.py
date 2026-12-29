from django.contrib.sitemaps import Sitemap
from django.urls import reverse

from core.models import SiteSettings, Topic
from core.sections import get_section
from core.sitemaps import ContentSitemap

from .models import Lesson


class LessonSitemap(ContentSitemap):
    model = Lesson
    section_key = "school"


class TopicSitemap(Sitemap):
    """The page of every topic, in the languages that have a lesson of it."""

    i18n = True
    alternates = True

    def items(self):
        if not get_section("school").is_enabled(SiteSettings.load()):
            return Topic.objects.none()
        return Topic.objects.filter(lessons__in=Lesson.objects.published()).distinct()

    def get_languages_for_item(self, topic):
        lessons = topic.lessons.published()
        return ["fa", "en"] if lessons.visible_in("en").exists() else ["fa"]

    def location(self, topic):
        return reverse("school:topic", args=[topic.slug])
