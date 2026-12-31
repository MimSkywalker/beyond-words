"""The text of a newsletter, from Markdown to the simple HTML and plain text of an email."""

import re
from html.parser import HTMLParser

import nh3
from django.conf import settings
from django.utils.safestring import mark_safe
from django.utils.translation import gettext_lazy as _

from core.finder import SiteFinder
from core.markdown import render_markdown

# Everything else is taken out, and its words stay. A mail program reads only these styles.
STYLES = {
    "p": "margin: 0 0 16px;",
    "h2": "margin: 24px 0 12px; font-size: 20px; line-height: 1.6;",
    "h3": "margin: 20px 0 8px; font-size: 17px; line-height: 1.6;",
    "ul": "margin: 0 0 16px; padding: 0 24px;",
    "ol": "margin: 0 0 16px; padding: 0 24px;",
    "li": "margin: 0 0 6px;",
    "a": "color: #444441;",
}
PLAIN_TAGS = {"strong", "b", "em", "i", "br"}
UNSUPPORTED = re.compile(r"<(?:img|table|pre|figure|details|input)\b|class=\"math-")


def render_body(newsletter):
    """Return the safe HTML for the email, and the messages for Fateme."""
    result = render_markdown(newsletter.body_md, newsletter.language, SiteFinder())
    warnings = list(result.warnings)
    if UNSUPPORTED.search(result.html):
        warnings.append(
            _("Pictures, tables, formulas, diagrams and boxes in the text do not work in an email.")
        )
    html = nh3.clean(
        result.html,
        tags={*STYLES, *PLAIN_TAGS},
        attributes={"a": {"href"}},
        set_tag_attribute_values={tag: {"style": style} for tag, style in STYLES.items()},
        url_schemes={"http", "https", "mailto", "tel"},
        # A link to a text of this site has no domain, and an email needs one.
        url_relative=("rewrite_with_base", settings.SITE_URL),
        link_rel=None,
    )
    return mark_safe(html), warnings  # noqa: S308


class TextMaker(HTMLParser):
    def __init__(self):
        super().__init__()
        self.pieces, self.links = [], []

    def handle_starttag(self, tag, attrs):
        if tag == "li":
            self.pieces.append("- ")
        elif tag == "br":
            self.pieces.append("\n")
        elif tag == "a":
            self.links.append((dict(attrs).get("href", ""), len(self.pieces)))

    def handle_endtag(self, tag):
        if tag == "a" and self.links:
            url, start = self.links.pop()
            if url and "".join(self.pieces[start:]).strip() != url:
                self.pieces.append(f" ({url})")
        elif tag == "li":
            self.pieces.append("\n")
        elif tag in ("p", "h2", "h3", "ul", "ol"):
            self.pieces.append("\n\n")

    def handle_data(self, data):
        # The new lines between the elements mean nothing in HTML.
        self.pieces.append(re.sub(r"\s*\n\s*", " ", data) if data.strip() else "")


def to_plain_text(html):
    maker = TextMaker()
    maker.feed(html)
    maker.close()
    return re.sub(r"\n{3,}", "\n\n", "".join(maker.pieces)).strip()
