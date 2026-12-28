from modeltranslation.translator import register, translator

from core.translation import ContentTranslationOptions, ordered_item_options

from .models import Lesson, LessonAttachment


@register(Lesson)
class LessonTranslationOptions(ContentTranslationOptions):
    pass


translator.register(LessonAttachment, ordered_item_options(LessonAttachment))
