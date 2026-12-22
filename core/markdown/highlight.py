"""Highlighted text: ==important==."""

from markdown_it.rules_inline.state_inline import Delimiter

MARKER = "="


def highlight_plugin(md):
    md.inline.add_terminator_char(MARKER)
    md.inline.ruler.before("emphasis", "highlight", find_markers)
    md.inline.ruler2.before("emphasis", "highlight", make_marks)


def find_markers(state, silent):
    if silent or state.src[state.pos] != MARKER:
        return False
    scanned = state.scanDelims(state.pos, True)
    if scanned.length != 2:
        # One "=" or a line of them is normal text.
        state.pending += MARKER * scanned.length
    else:
        state.push("text", "", 0).content = MARKER * 2
        state.delimiters.append(
            Delimiter(
                marker=ord(MARKER),
                length=0,
                token=len(state.tokens) - 1,
                end=-1,
                open=scanned.can_open,
                close=scanned.can_close,
            )
        )
    state.pos += scanned.length
    return True


def make_marks(state):
    nested = [meta["delimiters"] for meta in state.tokens_meta if meta and "delimiters" in meta]
    for delimiters in [state.delimiters, *nested]:
        for start in delimiters:
            if start.marker != ord(MARKER) or start.end == -1:
                continue
            for index, nesting in [(start.token, 1), (delimiters[start.end].token, -1)]:
                token = state.tokens[index]
                token.type = "mark_open" if nesting == 1 else "mark_close"
                token.tag = "mark"
                token.nesting = nesting
                token.markup = MARKER * 2
                token.content = ""
