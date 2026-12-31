"""A page for development only: a sample text with every feature, and the two editors."""

from django import forms
from django.conf import settings
from django.core.paginator import Paginator
from django.urls import reverse
from django.utils.translation import get_language
from django.views.generic import TemplateView

from .demo import sample_author, sample_cards, sample_episode, sample_questions
from .editor import MarkdownEditorWidget
from .faq import faq_json_ld
from .finder import SiteFinder
from .markdown import render_markdown
from .newsletter.forms import NewsletterForm
from .sharing import share_links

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
        address, questions = self.request.build_absolute_uri(), sample_questions(language)
        context = super().get_context_data(
            result=render_markdown(read_sample(language), language, SiteFinder()),
            palette=PALETTE,
            cards=sample_cards(language),
            author=sample_author(language),
            episode=sample_episode(language),
            questions=questions,
            faq_json_ld=faq_json_ld(questions),
            page_obj=Paginator(range(3), 1).page(1),
            sample_form=NewsletterForm(auto_id="sample_%s"),
            wrong_form=NewsletterForm({"email": "name@"}, auto_id="wrong_%s"),
            hidden_label_form=NewsletterForm(auto_id="hidden_label_%s"),
            share_url=address,
            share_links=share_links(address, "Styleguide"),
            login_url=f"{reverse('admin:login')}?next={self.request.path}",
            **kwargs,
        )
        # The preview of the editors answers only to staff.
        if user.is_active and user.is_staff:
            samples = {code: read_sample(code) for code, _name in settings.LANGUAGES}
            context["editors"] = EditorsForm(initial=samples)
        return context
