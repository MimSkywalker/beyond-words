from django.http import Http404
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.cache import patch_vary_headers
from django.utils.translation import get_language
from django.views.generic import TemplateView

from .languages import in_language, language_context, other_language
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


def page_not_found(request, exception):
    """The 404 page. It has no version in the other language, so the switch goes home."""
    home_url = in_language(other_language(), lambda: reverse("core:home"))
    context = language_context(request, {}, fallback_url=home_url)
    return render(request, "404.html", context, status=404)


class HomeView(SectionMixin, TemplateView):
    section_key = "home"
    template_name = "core/home.html"


class SectionPlaceholderView(SectionMixin, TemplateView):
    """Temporary first page of a section, until its own phase builds the real one."""

    template_name = "core/section_placeholder.html"


class ContentListMixin(SectionMixin):
    """For a ListView: only published items that exist in the current language."""

    def get_queryset(self):
        return super().get_queryset().published().visible_in(get_language())


class PartialListMixin:
    """For a list whose filter and pages change without a new page (static/js/live-list.js).

    The script asks with this header, and gets only `partial_template_name`: the element with
    data-live-list. The page itself includes the same template.
    """

    PARTIAL_HEADER = "X-Partial"
    partial_template_name = None

    def get_template_names(self):
        if self.PARTIAL_HEADER in self.request.headers:
            return [self.partial_template_name]
        return super().get_template_names()

    def dispatch(self, request, *args, **kwargs):
        response = super().dispatch(request, *args, **kwargs)
        # The two answers have the same address. A cache must not mix them.
        patch_vary_headers(response, [self.PARTIAL_HEADER])
        return response


class ContentDetailMixin(SectionMixin):
    """For a DetailView: a published item, or a redirect to Persian if it has no English."""

    def get_queryset(self):
        return super().get_queryset().published()

    def get(self, request, *args, **kwargs):
        self.object = self.get_object()
        if get_language() not in self.object.available_languages():
            return redirect(in_language("fa", self.object.get_absolute_url))
        return self.render_to_response(self.get_context_data(object=self.object))

    def get_context_data(self, **kwargs):
        urls = {
            language: in_language(language, self.object.get_absolute_url)
            for language in self.object.available_languages()
        }
        section_url = in_language(other_language(), self.section.get_absolute_url)
        return super().get_context_data(
            **language_context(self.request, urls, fallback_url=section_url), **kwargs
        )
