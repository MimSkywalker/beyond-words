from modeltranslation.translator import TranslationOptions, translator

from core.translation import ordered_item_options

from .models import Award, Certificate, Education, Experience, ResumeProfile, Skill, Talk

ITEM_MODELS = [Education, Certificate, Experience, Skill, Award, Talk]


class ResumeProfileTranslationOptions(TranslationOptions):
    fields = ("intro",)
    # An English page must never show a Persian text.
    fallback_languages = {"default": ()}


translator.register(ResumeProfile, ResumeProfileTranslationOptions)
for model in ITEM_MODELS:
    translator.register(model, ordered_item_options(model))
