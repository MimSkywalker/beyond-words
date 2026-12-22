from django.http import Http404
from django.views.generic import TemplateView

from .models import SiteSettings
from .sections import get_section


class SectionMixin:
    """Answer 404 while the section of this page is turned off in the site settings."""

    section_key = None

    def dispatch(self, request, *args, **kwargs):
        self.section = get_section(self.section_key)
        if not self.section.is_enabled(SiteSettings.load()):
            raise Http404("This section is turned off.")
        return super().dispatch(request, *args, **kwargs)

    def get_context_data(self, **kwargs):
        return super().get_context_data(section=self.section, **kwargs)


class HomeView(SectionMixin, TemplateView):
    section_key = "home"
    template_name = "core/home.html"


class SectionPlaceholderView(SectionMixin, TemplateView):
    """Temporary first page of a section, until its own phase builds the real one."""

    template_name = "core/section_placeholder.html"
