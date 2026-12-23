"""Ids for the headings, and the table of contents that points to them."""

import re

from django.utils.text import slugify

HALF_SPACE = "\u200c"
TOC_TAGS = ("h2", "h3")
TEXT_TYPES = ("text", "code_inline", "math_inline", "ipa", "latin", "tag")


def headings_plugin(md):
    md.core.ruler.push("headings", prepare_headings)


def prepare_headings(state):
    used = set()
    for index, token in enumerate(state.tokens):
        if token.type not in ("heading_open", "heading_close"):
            continue
        # The page title is the only first-level heading of a page.
        token.tag = "h2" if token.tag == "h1" else token.tag
        if token.type == "heading_open" and token.tag in TOC_TAGS:
            title = plain_text(state.tokens[index + 1])
            token.attrs = {"id": unique_id(title, used)}
            state.env["toc"].append(
                {"id": token.attrs["id"], "title": title, "level": int(token.tag[1])}
            )


def plain_text(inline):
    text = "".join(
        token.content if token.type in TEXT_TYPES else " " if token.type == "softbreak" else ""
        for token in inline.children
    )
    return " ".join(text.split())


def unique_id(title, used):
    """Make an id that keeps Persian letters. A repeated one gets -2, -3 and so on."""
    base = slugify(title.replace(HALF_SPACE, "-"), allow_unicode=True) or "section"
    base = re.sub(r"-{2,}", "-", base)
    candidate, number = base, 1
    while candidate in used:
        number += 1
        candidate = f"{base}-{number}"
    used.add(candidate)
    return candidate
