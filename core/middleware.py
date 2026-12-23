from django.conf import settings
from django.middleware.locale import LocaleMiddleware
from django.utils import translation


class UrlLocaleMiddleware(LocaleMiddleware):
    """Take the language from the URL only.

    Django's version also reads the browser language and a cookie. Here an address
    without a language prefix, such as the admin, is always in the default language.
    """

    def process_request(self, request):
        language = translation.get_language_from_path(request.path_info) or settings.LANGUAGE_CODE
        translation.activate(language)
        request.LANGUAGE_CODE = translation.get_language()
