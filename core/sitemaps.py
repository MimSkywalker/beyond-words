from django.contrib.sitemaps import Sitemap

from .models import SiteSettings
from .sections import enabled_sections, get_section


class SectionSitemap(Sitemap):
    """The homepage and the first page of every section that is turned on."""

    i18n = True
    alternates = True

    def items(self):
        return enabled_sections(SiteSettings.load())


class ContentSitemap(Sitemap):
    """Base for the items of one `ContentModel`, each in the languages it exists in.

    A subclass sets `model` and `section_key`, and is added to `SITEMAPS`.
    """

    i18n = True
    alternates = True
    model = None
    section_key = None

    def items(self):
        if not get_section(self.section_key).is_enabled(SiteSettings.load()):
            return self.model.objects.none()
        return self.model.objects.published()

    def get_languages_for_item(self, item):
        return item.available_languages()

    def lastmod(self, item):
        return item.updated_at


# Every app adds its own sitemap here, in the `ready()` of its `AppConfig`.
SITEMAPS = {"sections": SectionSitemap}
