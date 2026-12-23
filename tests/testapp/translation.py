from modeltranslation.translator import register

from core.translation import ContentTranslationOptions

from .models import Article


@register(Article)
class ArticleTranslationOptions(ContentTranslationOptions):
    pass
