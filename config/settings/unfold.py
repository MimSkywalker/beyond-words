"""The look and the menu of the admin (django-unfold)."""

from django.templatetags.static import static
from django.utils.translation import gettext_lazy as _

# The site palette. Everything below is one of these colors, or a mix of two of them.
GRAY = "#bec5ca"
PEACH = "#f6d9c8"
ORANGE = "#f0803c"
BACKGROUND = "#f8f7f4"
TEXT = "#444441"
CARD = "#ffffff"
BORDER = "#e4e5e2"

LIGHT_PEACH = "#fbece4"  # PEACH and CARD
LIGHT_GRAY = "#e5e8ea"  # GRAY and CARD
SOFT_ORANGE = "#f3ad82"  # ORANGE and PEACH
MIDDLE_GRAY = "#8f9392"  # GRAY and TEXT
DARK_GRAY = "#696b6a"  # GRAY and TEXT


def message_colors(light, strong):
    """Return the shades of a color that Unfold uses for messages, icons and errors."""
    return {
        **dict.fromkeys(["50", "100", "200"], light),
        **dict.fromkeys(["300", "400", "500", "600"], strong),
        **dict.fromkeys(["700", "800", "900", "950"], TEXT),
    }


UNFOLD = {
    "SITE_TITLE": _("Fateme Ebrahimipur"),
    "SITE_HEADER": _("Fateme Ebrahimipur"),
    "SITE_SUBHEADER": _("Site management"),
    "SITE_SYMBOL": "edit_note",
    "SITE_URL": "/",
    "THEME": "light",
    "BORDER_RADIUS": "6px",
    "STYLES": [lambda request: static("css/admin.css")],
    "COLORS": {
        "base": {
            "50": BACKGROUND,
            "100": "#f1f1ee",  # BACKGROUND and BORDER
            "200": BORDER,
            "300": GRAY,
            "400": MIDDLE_GRAY,
            "500": DARK_GRAY,
            **dict.fromkeys(["600", "700", "800", "900", "950"], TEXT),
        },
        "primary": {
            "50": LIGHT_PEACH,
            "100": PEACH,
            "200": PEACH,
            "300": SOFT_ORANGE,
            "400": SOFT_ORANGE,
            "500": ORANGE,
            "600": ORANGE,
            **dict.fromkeys(["700", "800", "900", "950"], TEXT),
        },
        # Unfold shows success in green, errors in red and so on. The site has none of those.
        "green": message_colors(LIGHT_GRAY, ORANGE),
        "red": message_colors(PEACH, ORANGE),
        "orange": message_colors(LIGHT_PEACH, ORANGE),
        "yellow": message_colors(LIGHT_PEACH, ORANGE),
        "blue": message_colors(BACKGROUND, GRAY),
    },
    "DASHBOARD_CALLBACK": "core.admin_menu.start_page",
    "SIDEBAR": {"navigation": "core.admin_menu.sidebar"},
}
