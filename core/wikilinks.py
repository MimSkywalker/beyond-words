"""The items of the site that a text can link to with [[Title]]."""

import unicodedata
from collections import defaultdict

from django.utils.text import format_lazy
from django.utils.translation import gettext_lazy as _

from .languages import in_language
from .models import SiteSettings
from .sections import get_section

# Each model with the key of its section. The order decides between items of the same moment.
LINKED_MODELS = {}

# Two ways to write the same letter, and the half-space (U+200C) that counts as a space.
SAME_CHARACTERS = str.maketrans({"\u064a": "\u06cc", "\u0643": "\u06a9", "\u200c": " "})


def register_wikilinks(section_key):
    """Let texts link to the items of a `ContentModel`. Use it above the model class."""

    def decorator(model):
        LINKED_MODELS[model] = section_key
        return model

    return decorator


def comparable_title(title):
    text = unicodedata.normalize("NFC", title or "").translate(SAME_CHARACTERS)
    return " ".join(text.casefold().split())


class LinkIndex:
    """Every item that has a page, by title and by address. It is read once and used many times."""

    def __init__(self):
        self.languages = {}

    def get(self, language):
        if language not in self.languages:
            self.languages[language] = self.build(language)
        return self.languages[language]

    def build(self, language):
        items = []
        site_settings = SiteSettings.load()
        for model, section_key in LINKED_MODELS.items():
            if get_section(section_key).is_enabled(site_settings):
                # The long texts are not needed here.
                long_fields = [
                    f"{name}_{code}" for name in ["body_md", "body_html"] for code in ["fa", "en"]
                ]
                items += (
                    model.objects.published()
                    .visible_in(language)
                    .defer(*long_fields)
                    .order_by("published_at", "pk")
                )
        # The first published item wins, so that a new one never takes over the old links.
        items.sort(key=lambda item: item.published_at)

        by_title, by_slug = defaultdict(list), defaultdict(list)
        for item in items:
            for title in {comparable_title(item.title_fa), comparable_title(item.title_en)}:
                by_title[title].append(item)
            by_slug[item.slug].append(item)
        return by_title, by_slug


def find_url(title, language, index, warn, current=None):
    """Return the URL of the item with this title or address, or None.

    `current` is the item that holds the text. It never links to itself.
    """
    by_title, by_slug = index.get(language)
    same_title = [item for item in by_title.get(comparable_title(title), []) if item != current]
    same_slug = [item for item in by_slug.get(title.strip().lower(), []) if item != current]
    if len(same_title) > 1:
        warn(
            format_lazy(
                _(
                    "“{title}” is the title of {items}. The link goes to the first one. "
                    "To choose another one, write its address, such as [[{address}|{title}]]."
                ),
                title=title,
                items=", ".join(
                    f"{item.title_fa} / {item.title_en} ({item.slug})" for item in same_title
                ),
                address=same_title[1].slug,
            )
        )
    for item in same_title or same_slug:
        return in_language(language, item.get_absolute_url)
    return None
