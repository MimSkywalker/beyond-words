from django.utils import translation


def fa(message):
    """Return the Persian text that visitors see for an English source string."""
    with translation.override("fa"):
        return translation.gettext(message)
