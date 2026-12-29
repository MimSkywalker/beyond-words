from django.apps import AppConfig
from django.utils.translation import gettext_lazy as _


class SchoolConfig(AppConfig):
    name = "school"
    verbose_name = _("Linguistics School")

    def ready(self):
        from core.sitemaps import SITEMAPS

        from .sitemaps import EpisodeSitemap, LessonSitemap, PodcastSitemap, TopicSitemap

        SITEMAPS.update(
            lessons=LessonSitemap,
            topics=TopicSitemap,
            podcast=PodcastSitemap,
            episodes=EpisodeSitemap,
        )
