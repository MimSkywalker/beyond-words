"""The homepage. It shows the newest items of other sections, so it is not in `core.views`."""

from django.utils.translation import get_language, gettext
from django.views.generic import TemplateView

from school.models import Episode, Lesson

from .models import Author, SiteSettings
from .newsletter.forms import NewsletterForm
from .sections import get_section
from .views import SectionMixin

LATEST_COUNT = 3


def latest(items):
    return items.published().visible_in(get_language())[:LATEST_COUNT]


def introduction():
    """Return the lines about Fateme from her profile. What is empty is left out."""
    author = Author.get_default()
    if author is None:
        return None
    name, role, degree = [
        (text or "").strip() for text in [author.name, author.role, author.field_and_degree]
    ]
    first_line = gettext(", ").join(text for text in [name, role] if text)
    if not first_line and not degree:
        return None
    return {"first_line": first_line, "second_line": degree, "initial": name[:1]}


class HomeView(SectionMixin, TemplateView):
    section_key = "home"
    template_name = "core/home.html"

    def get_context_data(self, **kwargs):
        site_settings = SiteSettings.load()
        lessons, episodes = [], []
        # Without these conditions, a link could lead to a section that answers 404.
        if get_section("school").is_enabled(site_settings):
            lessons = list(latest(Lesson.objects.select_related("topic")))
            if site_settings.show_podcast_on_home:
                episodes = list(latest(Episode.objects))
        return super().get_context_data(
            introduction=introduction(),
            lessons=lessons,
            episodes=episodes,
            newsletter_form=NewsletterForm(),
            show_resume=get_section("resume").is_enabled(site_settings),
            **kwargs,
        )
