"""The last step: only the HTML in these lists can reach a page."""

import re

import nh3
from django.conf import settings
from django.utils.text import format_lazy
from django.utils.translation import gettext_lazy as _

from .callouts import KINDS

TAGS = {
    *("p", "br", "hr", "h2", "h3", "h4", "h5", "h6", "div", "section", "span"),
    *("strong", "b", "em", "i", "u", "s", "del", "ins", "mark", "sub", "sup", "small"),
    *("abbr", "cite", "q", "bdi", "kbd", "code", "pre", "blockquote"),
    *("ul", "ol", "li", "dl", "dt", "dd", "input"),
    *("table", "thead", "tbody", "tr", "th", "td"),
    *("a", "img", "figure", "figcaption", "details", "summary", "ruby", "rt", "rp"),
}
ATTRIBUTES = {
    "*": {"lang", "dir", "title"},
    "a": {"href", "id", "aria-label"},
    "img": {"src", "alt", "width", "height", "loading"},
    "h2": {"id"},
    "h3": {"id"},
    "li": {"id"},
    "ol": {"start"},
    "th": {"style", "colspan", "rowspan"},
    "td": {"style", "colspan", "rowspan"},
    "details": {"open"},
    "input": {"checked", "disabled"},
}
CLASSES = {
    "span": {"tag", "ipa", "latin", "math-inline", "math-block"},
    "div": {
        "table-box",
        "math-block",
        "callout-body",
        "callout",
        *(f"callout-{kind}" for kind in KINDS),
    },
    "details": {"callout", *(f"callout-{kind}" for kind in KINDS)},
    "summary": {"callout-title"},
    "p": {"callout-title", "quote-source"},
    "pre": {"mermaid"},
    "ul": {"contains-task-list"},
    "ol": {"contains-task-list", "footnotes-list"},
    "li": {"task-list-item", "footnote-item"},
    "sup": {"footnote-ref"},
    "section": {"footnotes"},
    "a": {"footnote-backref"},
}
# An input can only be the box of a task list, which nobody can change.
INPUT_VALUES = {"input": {"type": {"checkbox"}}}
FORCED_VALUES = {"input": {"type": "checkbox", "disabled": ""}}

IMAGE_TAG = re.compile(r'<img(?: [\w-]+="[^"]*")*>')


def sanitize(html, warnings):
    def check_attribute(tag, name, value):
        # A picture from another site would send every visitor there.
        if tag == "img" and name == "src" and not is_local(value):
            warnings.append(
                format_lazy(
                    _("The image “{url}” is not on this site, so it is not shown."), url=value
                )
            )
            return None
        return value

    html = nh3.clean(
        html,
        tags=TAGS,
        attributes=ATTRIBUTES,
        allowed_classes=CLASSES,
        tag_attribute_values=INPUT_VALUES,
        set_tag_attribute_values=FORCED_VALUES,
        attribute_filter=check_attribute,
        filter_style_properties={"text-align"},
        url_schemes={"http", "https", "mailto", "tel"},
        link_rel=None,
    )
    return IMAGE_TAG.sub(lambda match: match[0] if ' src="' in match[0] else "", html)


def is_local(url):
    # Browsers ignore line breaks, tabs and other control characters in an address,
    # so with them it can lead to another place than the one we check.
    if re.search(r"[\x00-\x20\x7f]", url):
        return False
    # The uploaded files can later move to a storage service with its own address.
    if url.startswith(settings.MEDIA_URL):
        return True
    # Browsers read "\" as "/", and "//" starts the address of another site.
    return url.startswith("/") and not url.replace("\\", "/").startswith("//")
