from modeltranslation.translator import TranslationOptions, register

from .models import ContentModel, MediaImage, SiteSettings


@register(SiteSettings)
class SiteSettingsTranslationOptions(TranslationOptions):
    fields = ("site_name", "tagline", "intro", "hero_title", "hero_subtitle", "footer_text")


@register(MediaImage)
class MediaImageTranslationOptions(TranslationOptions):
    fields = ("caption", "alt")
    # An English page must never show a Persian caption.
    fallback_languages = {"default": ()}


class ContentTranslationOptions(TranslationOptions):
    """Base for the translations of every `ContentModel`.

    A subclass can add its own translated fields; the ones here are kept.
    """

    fields = (
        "title",
        "summary",
        "body_md",
        "seo_title",
        "seo_description",
        *ContentModel.CALCULATED_FIELDS,
    )
    required_languages = {"fa": ("title",), "en": ("title",)}
    # An empty English text must stay empty and never show the Persian one.
    fallback_languages = {"default": ()}


def ordered_item_options(model):
    """Return the translation options for a subclass of `OrderedItem`.

    English is never required to save an item. It only decides whether English shows it.
    """
    return type(
        f"{model.__name__}TranslationOptions",
        (TranslationOptions,),
        {
            "fields": (*model.required_texts, *model.optional_texts),
            "required_languages": {"fa": model.required_texts},
            "fallback_languages": {"default": ()},
        },
    )
