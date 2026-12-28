"""The questions under an item, also in the form that search engines read (JSON-LD)."""

import json
from html import unescape

from django.utils.html import strip_tags
from django.utils.safestring import mark_safe

# These characters could end the <script> element that holds the data.
SCRIPT_ESCAPES = {ord("<"): "\\u003C", ord(">"): "\\u003E", ord("&"): "\\u0026"}


def faq_json_ld(questions):
    """Return the `FAQPage` data as text for a <script type="application/ld+json">."""
    data = {
        "@context": "https://schema.org",
        "@type": "FAQPage",
        "mainEntity": [
            {
                "@type": "Question",
                "name": item.question,
                "acceptedAnswer": {"@type": "Answer", "text": plain_text(item.answer_html)},
            }
            for item in questions
        ],
    }
    text = json.dumps(data, ensure_ascii=False).translate(SCRIPT_ESCAPES)
    return mark_safe(text)  # noqa: S308


def plain_text(html):
    return " ".join(unescape(strip_tags(html)).split())
