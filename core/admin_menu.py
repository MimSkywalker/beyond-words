"""The menu and the start page of the admin, in the same order as the sections of the site."""

from django.contrib import admin
from django.utils.translation import gettext as _

from .sections import SECTIONS

DEFAULT_ICON = "article"


def ordered_apps(request):
    """Return the apps this user can manage. A new app appears here by itself."""
    apps = {app["app_label"]: app for app in admin.site.get_app_list(request)}
    titles = {section.key: section.label for section in SECTIONS} | {"auth": _("User account")}
    order = ["core", *(section.key for section in SECTIONS)]
    order += [label for label in apps if label not in titles and label != "core"]
    order.append("auth")

    # The registration order, and not the alphabet, decides the order inside an app.
    positions = {model: position for position, model in enumerate(admin.site._registry)}
    return [
        apps[label]
        | {
            "name": titles.get(label, apps[label]["name"]),
            "models": sorted(apps[label]["models"], key=lambda model: positions[model["model"]]),
        }
        for label in order
        if label in apps
    ]


def sidebar(request):
    return [
        {
            "title": app["name"],
            "separator": position > 0,
            "items": [menu_item(model, request) for model in app["models"] if model["admin_url"]],
        }
        for position, app in enumerate(ordered_apps(request))
    ]


def menu_item(model, request):
    model_admin = admin.site.get_model_admin(model["model"])
    item = {
        "title": model["name"],
        "link": model["admin_url"],
        "icon": getattr(model_admin, "menu_icon", DEFAULT_ICON),
    }
    # A number next to the name, such as the unread messages. An empty one is not shown.
    if get_badge := getattr(model_admin, "get_menu_badge", None):
        item |= {"badge": get_badge(request), "badge_variant": "primary"}
    return item


def start_page(request, context):
    return context | {"app_list": ordered_apps(request)}
