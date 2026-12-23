"""A page for development only: a sample text with every feature, and the two editors."""

from django import forms
from django.conf import settings
from django.urls import reverse
from django.utils.translation import get_language
from django.views.generic import TemplateView

from .demo import sample_cards
from .editor import MarkdownEditorWidget
from .finder import SiteFinder
from .markdown import render_markdown

SAMPLES = settings.BASE_DIR / "core/demo_data"
PALETTE = ["gray", "peach", "orange", "bg", "text", "card", "border"]


def read_sample(language):
    return (SAMPLES / f"styleguide.{language}.md").read_text(encoding="utf-8")


class EditorsForm(forms.Form):
    """Both editors. Nothing on this page is ever saved."""

    fa = forms.CharField(widget=MarkdownEditorWidget("fa"))
    en = forms.CharField(widget=MarkdownEditorWidget("en"))


class StyleguideView(TemplateView):
    template_name = "core/styleguide.html"

    def get_context_data(self, **kwargs):
        language, user = get_language(), self.request.user
        context = super().get_context_data(
            result=render_markdown(read_sample(language), language, SiteFinder()),
            palette=PALETTE,
            cards=sample_cards(language),
            login_url=f"{reverse('admin:login')}?next={self.request.path}",
            **kwargs,
        )
        # The preview of the editors answers only to staff.
        if user.is_active and user.is_staff:
            samples = {code: read_sample(code) for code, _name in settings.LANGUAGES}
            context["editors"] = EditorsForm(initial=samples)
        return context
