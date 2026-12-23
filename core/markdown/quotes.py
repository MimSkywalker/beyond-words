"""The source of a quote: its last line, if that line starts with a dash."""

import re

from markdown_it.token import Token

DASH = re.compile(r"[ \t]*(?:[\u2013\u2014]|--(?!-))[ \t]*(?=\S)")
# The sign of a forced line break, at the end of the line before the source.
LINE_BREAK = re.compile(r"(?:\\|[ \t]+)$")


def quotes_plugin(md):
    # Before the inline step, so that Markdown inside the source works too.
    md.core.ruler.after("callouts", "quote_sources", mark_sources)


def mark_sources(state):
    tokens = state.tokens
    # From the end, so that the numbers of the tokens before a quote stay correct.
    for start in reversed(range(len(tokens))):
        kind = tokens[start].type
        if kind == "blockquote_open" or (kind == "callout_body_open" and is_quote(tokens, start)):
            mark_source(tokens, start)


def is_quote(tokens, body_start):
    """Tell whether this is the text of a [!quote] callout and not of another kind."""
    # Before it come the opening of the box and the three tokens of its title.
    return tokens[body_start - 4].attrs["class"] == "callout callout-quote"


def mark_source(tokens, start):
    closing = tokens[start].type.replace("_open", "_close")
    end = next(
        index
        for index in range(start, len(tokens))
        if tokens[index].type == closing and tokens[index].level == tokens[start].level
    )
    # The end of a list or of another quote is not the end of a paragraph.
    if tokens[end - 1].type != "paragraph_close":
        return
    paragraph, text = tokens[end - 3], tokens[end - 2]
    before, _separator, last = text.content.rpartition("\n")
    dash = DASH.match(last)
    others = [token.content for token in tokens[start:end] if token.type == "inline"][:-1]
    if not dash or not (before or end - 3 > start + 1):
        return
    # A dialogue has more than one line that starts with a dash.
    if any(DASH.match(line) for content in [*others, before] for line in content.split("\n")):
        return

    source = last[dash.end() :]
    if not before:
        text.content = source
        paragraph.attrs["class"] = "quote-source"
        return
    text.content = LINE_BREAK.sub("", before)
    level = paragraph.level
    tokens[end:end] = [
        Token("paragraph_open", "p", 1, {"class": "quote-source"}, level=level, block=True),
        Token("inline", "", 0, content=source, children=[], level=level + 1, map=text.map),
        Token("paragraph_close", "p", -1, level=level, block=True),
    ]
