from datetime import UTC, datetime

import factory

from .models import Article


class ArticleFactory(factory.django.DjangoModelFactory):
    """A published article that is written in Persian only."""

    class Meta:
        model = Article

    title_fa = factory.Sequence(lambda number: f"مقالهٔ {number}")
    title_en = factory.Sequence(lambda number: f"Article {number}")
    body_md_fa = "متن فارسی"
    status = Article.Status.PUBLISHED
    published_at = datetime(2026, 12, 9, 12, tzinfo=UTC)

    class Params:
        translated = factory.Trait(show_in_english=True, body_md_en="English text")
