from dataclasses import dataclass

from django.urls import reverse
from django.utils.functional import Promise
from django.utils.translation import gettext_lazy as _


@dataclass(frozen=True)
class Section:
    key: str
    label: str | Promise
    url_name: str
    # The SiteSettings field that turns the section on. None means always on.
    flag: str | None = None

    def is_enabled(self, site_settings):
        return self.flag is None or getattr(site_settings, self.flag)

    def get_absolute_url(self):
        return reverse(self.url_name)


# The order of the menu and the footer.
SECTIONS = [
    Section("home", _("Home"), "core:home"),
    Section("resume", _("Résumé"), "resume:index", "show_resume"),
    Section("publications", _("Publications"), "publications:index", "show_publications"),
    Section("school", _("Linguistics School"), "school:index", "show_school"),
    Section("journal", _("Journal"), "journal:index", "show_journal"),
    Section("contact", _("Contact"), "contact:index", "show_contact"),
]


def get_section(key):
    return next(section for section in SECTIONS if section.key == key)


def enabled_sections(site_settings):
    return [section for section in SECTIONS if section.is_enabled(site_settings)]
