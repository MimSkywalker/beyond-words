"""Render saved texts again, because their links and images depend on other items."""

import logging
from dataclasses import dataclass, field

from django.apps import apps
from django.contrib import messages
from django.db import models, transaction
from django.utils.translation import gettext as _

from .models import RenderedTextMixin
from .wikilinks import LinkIndex

logger = logging.getLogger(__name__)

LINK_START = "[["


@dataclass
class Result:
    checked: int = 0
    changed: int = 0
    failed: list = field(default_factory=list)


def rerender_content(only_with_links=False):
    """Render every item again. An item that fails does not stop the others."""
    result, index = Result(), LinkIndex()
    for model in apps.get_models():
        if not issubclass(model, RenderedTextMixin):
            continue
        items = model.objects.order_by("pk")
        if only_with_links:
            items = items.filter(
                models.Q(**{f"{model.MARKDOWN_FIELD}_fa__contains": LINK_START})
                | models.Q(**{f"{model.MARKDOWN_FIELD}_en__contains": LINK_START})
            )
        for item in items:
            result.checked += 1
            try:
                with transaction.atomic():
                    result.changed += rerender_item(item, index)
            except Exception:
                logger.exception("Could not render %s %s again.", model._meta.label, item.pk)
                result.failed.append(str(item))
    return result


def rerender_item(item, index):
    """Save the calculated fields if they changed, and nothing else. Return whether they did."""
    before = item.calculated_values()
    item.render_texts(index)
    after = item.calculated_values()
    if after == before:
        return False
    # A plain queryset, because the one of modeltranslation changes the field names.
    # It also leaves the date of the last change alone.
    models.QuerySet(type(item)).filter(pk=item.pk).update(**after)
    return True


def rerender_links_after_commit(request):
    """Update the links and images of all texts, after the change in the admin is saved.

    The change is already safe at that moment, so a failure here can only give a warning.
    """

    def run():
        try:
            failed = rerender_content(only_with_links=True).failed
        except Exception:
            logger.exception("Could not update the links after a change in the admin.")
            messages.warning(
                request,
                _("Your change is saved, but the links in the other texts could not be updated."),
            )
            return
        if failed:
            messages.warning(
                request,
                _("Your change is saved, but the links in these texts could not be updated: %s")
                % ", ".join(failed),
            )

    transaction.on_commit(run)
