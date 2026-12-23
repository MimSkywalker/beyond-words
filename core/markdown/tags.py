"""Obsidian tags: #syntax becomes a plain label without a link."""

import re

from markdown_it.common.utils import escapeHtml

# Letters, digits, _ and -, with "/" for nested tags. A tag can hold a half-space (U+200C)
# and the marks above and below Persian and Latin letters.
TAG = re.compile(r"#([\w\u200c/\u0300-\u036f\u064b-\u065f\u0670-]+)")
HEX_COLOR = re.compile(r"(?:[0-9a-f]{3,4}|[0-9a-f]{6}|[0-9a-f]{8})", re.IGNORECASE)
CAN_COME_BEFORE = "([{\u00ab\"'"


def tags_plugin(md):
    md.inline.add_terminator_char("#")
    md.inline.ruler.before("link", "tag", find_tag)
    md.add_render_rule("tag", render_tag)


def find_tag(state, silent):
    if state.src[state.pos] != "#" or state.linkLevel:
        return False
    before = state.src[state.pos - 1] if state.pos else " "
    if not (before.isspace() or before in CAN_COME_BEFORE):
        return False
    match = TAG.match(state.src, state.pos)
    if not match:
        return False
    name = match[1].rstrip("/-\u200c")
    if not any(character.isalpha() for character in name) or HEX_COLOR.fullmatch(name):
        return False
    if not silent:
        state.push("tag", "span", 0).content = f"#{name}"
    state.pos += len(name) + 1
    return True


def render_tag(self, tokens, index, options, env):
    return f'<span class="tag" dir="auto">{escapeHtml(tokens[index].content)}</span>'
