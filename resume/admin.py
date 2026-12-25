from django.contrib import admin
from django.db import models
from django.utils.translation import gettext_lazy as _
from modeltranslation.admin import TranslationAdmin
from unfold.admin import ModelAdmin
from unfold.widgets import UnfoldAdminTextInputWidget

from core.admin import LanguageLabelsMixin, OrderedItemAdmin, SingleRowMixin

from .models import Award, Certificate, Education, Experience, ResumeProfile, Skill, Talk


@admin.register(ResumeProfile)
class ResumeProfileAdmin(SingleRowMixin, LanguageLabelsMixin, ModelAdmin, TranslationAdmin):
    menu_icon = "contact_page"
    fields = ["intro", "pdf_fa", "pdf_en"]


class ResumeItemAdmin(OrderedItemAdmin):
    """Base of the admin pages of every list of the résumé."""

    formfield_overrides = {
        # A number input of the browser can refuse the Persian digits of a Persian keyboard.
        models.PositiveSmallIntegerField: {
            "widget": UnfoldAdminTextInputWidget(attrs={"inputmode": "numeric"})
        },
        models.URLField: {"assume_scheme": "https"},
    }

    @admin.display(description=_("date"))
    def date_text(self, obj):
        return obj.date_text


PERIOD_FIELDS = [
    ("start_year_jalali", "start_year_gregorian"),
    ("end_year_jalali", "end_year_gregorian"),
]
YEAR_FIELDS = [("year_jalali", "year_gregorian")]


@admin.register(Education)
class EducationAdmin(ResumeItemAdmin):
    menu_icon = "school"
    list_texts = ["heading_text", "university", "date_text"]
    detail_fields = PERIOD_FIELDS

    @admin.display(description=_("degree and field of study"))
    def heading_text(self, obj):
        return obj.heading


@admin.register(Certificate)
class CertificateAdmin(ResumeItemAdmin):
    menu_icon = "workspace_premium"
    list_texts = ["name", "institution", "date_text"]
    detail_fields = YEAR_FIELDS


@admin.register(Experience)
class ExperienceAdmin(ResumeItemAdmin):
    menu_icon = "work"
    list_texts = ["title", "kind", "place", "date_text"]
    detail_fields = ["kind", *PERIOD_FIELDS]


@admin.register(Skill)
class SkillAdmin(ResumeItemAdmin):
    menu_icon = "psychology"
    list_texts = ["name", "kind", "level"]
    detail_fields = ["kind", "level"]


@admin.register(Award)
class AwardAdmin(ResumeItemAdmin):
    menu_icon = "trophy"
    list_texts = ["title", "awarding_body", "date_text"]
    detail_fields = YEAR_FIELDS


@admin.register(Talk)
class TalkAdmin(ResumeItemAdmin):
    menu_icon = "campaign"
    list_texts = ["title", "event", "date_text"]
    detail_fields = [*YEAR_FIELDS, ("month_jalali", "month_gregorian"), "url"]
