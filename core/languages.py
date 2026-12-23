from django.conf import settings
from django.urls import translate_url
from django.utils import translation


def other_language():
    return "en" if translation.get_language() == "fa" else "fa"


def in_language(language, get_url):
    """Call a function that builds a URL while the given language is active."""
    with translation.override(language):
        return get_url()


def same_page_urls(request):
    """Return the URL of this page in every language, for a page that is not one content item."""
    if not translation.get_language_from_path(request.path_info):
        return {}
    return {code: translate_url(request.path, code) for code, _ in settings.LANGUAGES}


def language_context(request, urls, fallback_url):
    """Build the template values for the hreflang tags and the language switch.

    `urls` holds only the languages in which this page really exists.
    The switch uses `fallback_url` when the page does not exist in the other language.
    """
    return {
        "language_alternates": [
            {"language": language, "url": request.build_absolute_uri(url)}
            for language, url in urls.items()
        ],
        "other_language": other_language(),
        "language_switch_url": urls.get(other_language(), fallback_url),
    }
