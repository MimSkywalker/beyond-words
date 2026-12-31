from django.contrib import admin, messages
from django.core.exceptions import PermissionDenied
from django.db import models
from django.http import JsonResponse
from django.urls import path, reverse
from django.utils.html import format_html
from django.utils.translation import gettext_lazy as _
from django.views.decorators.http import require_POST
from modeltranslation.admin import TranslationStackedInline
from unfold.admin import StackedInline

from core.admin import ContentAdmin, FAQInline, LeftToRightMixin, OrderedInlineMixin
from core.models import Author
from core.validators import PODCAST_IMAGE_MIN

from .audio_probe import AudioError, read_audio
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
        "audio_reader",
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
    readonly_fields = ["audio_reader", *ContentAdmin.readonly_fields]
    inlines = [FAQInline]

    class Media:
        js = ["js/audio-reader.js"]

    def get_urls(self):
        view = self.admin_site.admin_view(require_POST(self.read_audio_view))
        return [path("read-audio/", view, name="school_episode_read_audio"), *super().get_urls()]

    def read_audio_view(self, request):
        """Answer with the size and the duration of the file at a link. Nothing is saved."""
        if not (self.has_add_permission(request) or self.has_change_permission(request)):
            raise PermissionDenied
        try:
            audio = read_audio(request.POST.get("url", ""))
        except AudioError as error:
            text = _("%(problem)s You can also fill in the size and the duration by hand.")
            return JsonResponse({"message": text % {"problem": error}})
        message = _("The size and the duration are filled in.")
        if audio.is_estimate:
            message = _(
                "The size and the duration are filled in. The file does not say its duration, so "
                "it is an estimate. Please check it."
            )
        # `str` writes the duration as hours, minutes and seconds.
        return JsonResponse(
            {"message": message, "file_size": audio.size, "duration": str(audio.duration)}
        )

    @admin.display(description=_("size and duration"))
    def audio_reader(self, obj):
        return format_html(
            '<span class="audio-reader"><button type="button" data-read-audio="{}" '
            'data-working="{}" data-failed="{}">{}</button><span role="status"></span></span>',
            reverse("admin:school_episode_read_audio"),
            _("Reading the file…"),
            _("The answer did not arrive. Load the page again, or fill in the values by hand."),
            _("Read size and duration from the link"),
        )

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
