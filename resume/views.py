from django.utils.translation import get_language
from django.views.generic import TemplateView

from core.views import SectionMixin

from .models import Award, Certificate, Education, Experience, ResumeProfile, Skill, Talk


class ResumeView(SectionMixin, TemplateView):
    """The whole résumé on one page. It exists in both languages, whatever is translated."""

    section_key = "resume"
    template_name = "resume/resume.html"

    def get_context_data(self, **kwargs):
        language = get_language()

        def visible(model):
            return list(model.objects.visible_in(language))

        profile = ResumeProfile.load()
        pdf_file, pdf_language = profile.pdf_for(language) or (None, None)
        skills = visible(Skill)
        return super().get_context_data(
            profile=profile,
            pdf_file=pdf_file,
            pdf_language=pdf_language,
            education=visible(Education),
            certificates=visible(Certificate),
            experience=visible(Experience),
            skills=[item for item in skills if item.kind == Skill.Kind.SKILL],
            languages=[item for item in skills if item.kind == Skill.Kind.LANGUAGE],
            awards=visible(Award),
            talks=visible(Talk),
            **kwargs,
        )
