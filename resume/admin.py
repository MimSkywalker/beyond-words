from django.contrib import admin
from django.db import models
from django.utils.translation import gettext_lazy as _
from modeltranslation.admin import TranslationAdmin
from unfold.admin import ModelAdmin
from unfold.widgets import UnfoldAdminTextInputWidget

from core.admin import LanguageLabelsMixin, SingleRowMixin

from .models import Award, Certificate, Education, Experience, ResumeProfile, Skill, Talk


@admin.register(ResumeProfile)
class ResumeProfileAdmin(SingleRowMixin, LanguageLabelsMixin, ModelAdmin, TranslationAdmin):
    menu_icon = "contact_page"
    fields = ["intro", "pdf_fa", "pdf_en"]


class ResumeItemAdmin(LanguageLabelsMixin, ModelAdmin, TranslationAdmin):
    """Base of the admin pages of every `ResumeItem`.

    A subclass sets `list_texts`, the columns of the list, and `detail_fields`,
    the fields without a translation.
    """

    list_texts = []
    detail_fields = []
    show_language_in_labels = False

    # Dragging a row only fills in the hidden numbers of the rows that are on the page, and the
    # "Save" button stores them. So the list is always complete and in its real order:
    # there are no filters, no search, no sorting by a column and no second page.
    ordering_field = "order"
    hide_ordering_field = True
    list_before_template = "resume/admin_order_hint.html"
    list_per_page = 1000
    sortable_by = []

    formfield_overrides = {
        # A number input of the browser can refuse the Persian digits of a Persian keyboard.
        models.PositiveSmallIntegerField: {
            "widget": UnfoldAdminTextInputWidget(attrs={"inputmode": "numeric"})
        },
        models.URLField: {"assume_scheme": "https"},
    }

    def get_list_display(self, request):
        return [*self.list_texts, "english_status_text", self.ordering_field]

    def get_fieldsets(self, request, obj=None):
        texts = [*self.model.required_texts, *self.model.optional_texts]
        required = [self.model._meta.get_field(name) for name in self.model.required_texts]
        english_note = _("The English page shows this item when these are filled in: %s") % (
            _(", ").join(str(field.verbose_name) for field in required)
        )
        return [
            (_("Persian"), {"fields": [f"{name}_fa" for name in texts]}),
            (
                _("English"),
                {"fields": [f"{name}_en" for name in texts], "description": english_note},
            ),
            (_("Details"), {"fields": self.detail_fields}),
        ]

    @admin.display(description=_("in the English section"))
    def english_status_text(self, obj):
        return obj.english_status.label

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
