from modeltranslation.translator import TranslationOptions, translator

from .models import Award, Certificate, Education, Experience, ResumeProfile, Skill, Talk

ITEM_MODELS = [Education, Certificate, Experience, Skill, Award, Talk]


class ResumeProfileTranslationOptions(TranslationOptions):
    fields = ("intro",)
    # An English page must never show a Persian text.
    fallback_languages = {"default": ()}


def item_options(model):
    """English is never required to save an item. It only decides whether English shows it."""
    return type(
        f"{model.__name__}TranslationOptions",
        (TranslationOptions,),
        {
            "fields": (*model.required_texts, *model.optional_texts),
            "required_languages": {"fa": model.required_texts},
            "fallback_languages": {"default": ()},
        },
    )


translator.register(ResumeProfile, ResumeProfileTranslationOptions)
for model in ITEM_MODELS:
    translator.register(model, item_options(model))
