from django.contrib import admin, messages
from django.db import models
from django.utils.translation import gettext_lazy as _
from modeltranslation.admin import TranslationStackedInline
from unfold.admin import StackedInline

from core.admin import ContentAdmin, FAQInline, LeftToRightMixin, OrderedInlineMixin
from core.models import Author
from core.validators import PODCAST_IMAGE_MIN

from .models import Episode, Lesson, LessonAttachment
from .platforms import PLATFORMS


class AttachmentInline(OrderedInlineMixin, StackedInline, TranslationStackedInline):
    model = LessonAttachment
    fields = ["title_fa", "title_en", "file", "order"]


@admin.register(Lesson)
class LessonAdmin(ContentAdmin):
    menu_icon = "menu_book"
    general_fields = ["topic", "author", *ContentAdmin.general_fields]
    list_display = ["title", "topic", "status", "published_date", "show_in_english"]
    list_filter = ["topic", *ContentAdmin.list_filter]
    list_select_related = ["topic"]
    inlines = [AttachmentInline, FAQInline]

    def get_changeform_initial_data(self, request):
        return {"author": Author.get_default()} | super().get_changeform_initial_data(request)


@admin.register(Episode)
class EpisodeAdmin(LeftToRightMixin, ContentAdmin):
    menu_icon = "podcasts"
    platform_fields = [f"{platform.key}_url" for platform in PLATFORMS]
    general_fields = [
        "number",
        "audio_url",
        "duration",
        "file_size",
        *ContentAdmin.general_fields,
        "topic",
        *platform_fields,
    ]
    left_to_right_fields = ["audio_url", "duration", *platform_fields]
    # A link typed without "https://" gets it, instead of the old "http://".
    formfield_overrides = {models.URLField: {"assume_scheme": "https"}}
    list_display = ["title", "number", "status", "published_date", "show_in_english"]
    list_filter = ["topic", *ContentAdmin.list_filter]
    inlines = [FAQInline]

    def get_changeform_initial_data(self, request):
        return {"number": Episode.next_number()} | super().get_changeform_initial_data(request)

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        field = super().formfield_for_dbfield(db_field, request, **kwargs)
        if field and db_field.name == "cover":
            # Not the horizontal picture of the other texts.
            field.help_text = db_field.help_text
        return field

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        if "cover" in form.changed_data and obj.cover and obj.cover_side < PODCAST_IMAGE_MIN:
            messages.warning(
                request,
                _(
                    "The logo is smaller than 1400 pixels. The site shows it, but podcast apps "
                    "will show the podcast cover for this episode."
                ),
            )
        if obj.audio_url.startswith("http://"):
            messages.warning(
                request,
                _(
                    "The link of the audio file starts with http://. Browsers may refuse to play "
                    "it, so use a link that starts with https://."
                ),
            )
