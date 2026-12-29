from django.contrib import admin
from modeltranslation.admin import TranslationStackedInline
from unfold.admin import StackedInline

from core.admin import ContentAdmin, FAQInline, OrderedInlineMixin
from core.models import Author

from .models import Lesson, LessonAttachment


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
