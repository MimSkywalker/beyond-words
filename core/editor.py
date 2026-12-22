"""The Markdown editor of the admin, and the address that fills its preview."""

import json

from django.apps import apps
from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.http import HttpResponseBadRequest, JsonResponse
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import translation
from django.utils.translation import gettext as _
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST
from unfold.widgets import UnfoldAdminTextareaWidget

from .finder import SiteFinder
from .markdown import render_markdown
from .models import ContentModel


class MarkdownEditorWidget(UnfoldAdminTextareaWidget):
    """A text area that `static/js/markdown-editor.js` turns into an editor with a preview."""

    def __init__(self, language, item=None, attrs=None):
        super().__init__(attrs)
        self.language = language
        self.item = item

    class Media:
        css = {"all": ["vendor/easymde/easymde.min.css", "css/markdown-editor.css"]}
        js = ["vendor/easymde/easymde.min.js", "js/markdown-editor.js"]

    def get_context(self, name, value, attrs):
        editor_attrs = {
            "data-markdown-editor": self.language,
            "data-preview-url": reverse("markdown_preview"),
            "data-item": self.item or "",
            "data-labels": json.dumps(editor_labels(), ensure_ascii=False),
        }
        return super().get_context(name, value, {**(attrs or {}), **editor_attrs})


def editor_labels():
    return {
        "bold": _("Bold"),
        "italic": _("Italic"),
        "highlight": _("Highlight"),
        "heading2": _("Heading"),
        "heading3": _("Smaller heading"),
        "quote": _("Quote"),
        "callout": _("Note box"),
        "list": _("List"),
        "numbers": _("Numbered list"),
        "table": _("Table"),
        "link": _("Link to another site"),
        "wikilink": _("Link to a text of this site"),
        "image": _("Image from the image library"),
        "formula": _("Formula"),
        "diagram": _("Diagram"),
        "footnote": _("Footnote"),
        "undo": _("Undo"),
        "redo": _("Redo"),
        "preview": _("Preview"),
        "failed": _("The preview could not be updated. Your text is not lost."),
        "login": _("You are logged out. Log in on another tab, then continue here."),
    }


@require_POST
@never_cache
def markdown_preview(request):
    """Return a text as the site will show it: the same engine, scripts and safety rules."""
    if not (request.user.is_active and request.user.is_staff):
        raise PermissionDenied
    language = request.POST.get("language")
    if language not in dict(settings.LANGUAGES):
        return HttpResponseBadRequest()
    finder = SiteFinder(current=find_item(request.POST.get("item", "")))
    result = render_markdown(request.POST.get("text", ""), language, finder)
    with translation.override(language):
        page = render_to_string("core/markdown_preview.html", {"result": result})
    # The page is in the language of the text, and the warnings in the one of the admin.
    return JsonResponse({"page": page, "warnings": [str(warning) for warning in result.warnings]})


def find_item(value):
    """Return the item that is being edited, from "journal.article:5"."""
    label, _separator, pk = value.partition(":")
    try:
        model = apps.get_model(label)
        if issubclass(model, ContentModel):
            return model.objects.filter(pk=pk).first()
    except (LookupError, ValueError):
        pass
    return None
