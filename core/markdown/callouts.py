"""Obsidian callouts: a quote that starts with [!note], and folds with [!note]- or [!note]+."""

import re

from django.utils.translation import pgettext_lazy
from markdown_it.token import Token

FIRST_LINE = re.compile(r"\[!([^\]|\n]+)(?:\|[^\]\n]*)?\]([+-]?)[ \t]*([^\n]*)(?:\n|$)")

# Every type name of Obsidian, and our own "reading": the kind that decides the look, and the
# default title.
TYPES = {
    "note": ("note", pgettext_lazy("callout", "Note")),
    "abstract": ("abstract", pgettext_lazy("callout", "Abstract")),
    "summary": ("abstract", pgettext_lazy("callout", "Summary")),
    "tldr": ("abstract", pgettext_lazy("callout", "In short")),
    "info": ("info", pgettext_lazy("callout", "Info")),
    "todo": ("todo", pgettext_lazy("callout", "To do")),
    "tip": ("tip", pgettext_lazy("callout", "Tip")),
    "hint": ("tip", pgettext_lazy("callout", "Hint")),
    "important": ("tip", pgettext_lazy("callout", "Important")),
    "reading": ("reading", pgettext_lazy("callout", "Further reading")),
    "success": ("success", pgettext_lazy("callout", "Success")),
    "check": ("success", pgettext_lazy("callout", "Check")),
    "done": ("success", pgettext_lazy("callout", "Done")),
    "question": ("question", pgettext_lazy("callout", "Question")),
    "help": ("question", pgettext_lazy("callout", "Help")),
    "faq": ("question", pgettext_lazy("callout", "Common question")),
    "warning": ("warning", pgettext_lazy("callout", "Warning")),
    "caution": ("warning", pgettext_lazy("callout", "Caution")),
    "attention": ("warning", pgettext_lazy("callout", "Attention")),
    "failure": ("failure", pgettext_lazy("callout", "Failure")),
    "fail": ("failure", pgettext_lazy("callout", "Fail")),
    "missing": ("failure", pgettext_lazy("callout", "Missing")),
    "danger": ("danger", pgettext_lazy("callout", "Danger")),
    "error": ("danger", pgettext_lazy("callout", "Error")),
    "bug": ("bug", pgettext_lazy("callout", "Bug")),
    "example": ("example", pgettext_lazy("callout", "Example")),
    "quote": ("quote", pgettext_lazy("callout", "Quote")),
    "cite": ("quote", pgettext_lazy("callout", "Citation")),
}
KINDS = {kind for kind, _ in TYPES.values()}


def callouts_plugin(md):
    # Before the inline step, so that Markdown inside the title works too.
    md.core.ruler.after("block", "callouts", make_callouts)


def make_callouts(state):
    tokens = state.tokens
    # From the end, so that the numbers of the tokens before a callout stay correct.
    for start in reversed(range(len(tokens))):
        if tokens[start].type != "blockquote_open" or tokens[start + 1].type != "paragraph_open":
            continue
        text = tokens[start + 2]
        match = FIRST_LINE.match(text.content)
        if not match:
            continue
        level = tokens[start].level
        end = next(
            index
            for index in range(start, len(tokens))
            if tokens[index].type == "blockquote_close" and tokens[index].level == level
        )
        text.content = text.content[match.end() :]
        # Skip the first paragraph if the title line was all of it.
        body = tokens[start + 1 if text.content.strip() else start + 4 : end]
        tokens[start : end + 1] = callout_tokens(match, body, level, text.map)


def callout_tokens(match, body, level, source_map):
    name, fold, title = match[1].strip().lower(), match[2], match[3].strip()
    kind, label = TYPES.get(name, ("note", None))
    is_written = bool(title)
    if not title:
        title = str(label) if label else match[1].strip().capitalize()

    box_tag, title_tag = ("details", "summary") if fold else ("div", "p")
    attributes = {"class": f"callout callout-{kind}"}
    if fold == "+":
        attributes["open"] = ""

    def block(name, tag, nesting, attrs=None):
        return Token(name, tag, nesting, attrs=attrs or {}, level=level, block=True)

    heading = Token("inline", "", 0, content=title, children=[], level=level + 1, map=source_map)
    # The word count leaves out a title that nobody wrote.
    heading.meta["is_written"] = is_written
    tokens = [
        block("callout_open", box_tag, 1, attributes),
        block("callout_title_open", title_tag, 1, {"class": "callout-title"}),
        heading,
        block("callout_title_close", title_tag, -1),
    ]
    if body:
        tokens += [
            block("callout_body_open", "div", 1, {"class": "callout-body"}),
            *body,
            block("callout_body_close", "div", -1),
        ]
    return [*tokens, block("callout_close", box_tag, -1)]
