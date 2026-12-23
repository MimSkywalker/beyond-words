"""Remove Obsidian comments: %%hidden text%%, on one line or on many."""

import re

from django.utils.translation import gettext_lazy as _

# A code block can also start inside a quote or a list item.
FENCE = re.compile(r"[ \t>]*(?:(?:[-*+]|\d+[.)])[ \t]+)*(`{3,}|~{3,})")
MARKER = "%%"


def comments_plugin(md):
    md.core.ruler.before("block", "comments", remove_comments)


def remove_comments(state):
    if MARKER in state.src:
        state.src, is_closed = strip_comments(state.src)
        if not is_closed:
            state.env["warnings"].append(
                _("A comment was opened with %% but never closed, so the text after it is hidden.")
            )


def strip_comments(text):
    """Return the text without its comments, and whether every comment was closed."""
    result = []
    position, line_start, fence = 0, True, None
    while position < len(text):
        if line_start:
            line_end = text.find("\n", position)
            line_end = len(text) if line_end == -1 else line_end + 1
            line = text[position:line_end]
            marker = FENCE.match(line)
            if fence:
                # The closing marker is at least as long, with nothing after it.
                if (
                    marker
                    and marker[1].startswith(fence)
                    and not line[marker.end() :].strip("`~ \n")
                ):
                    fence = None
            elif marker:
                fence = marker[1]
            if fence or marker:
                result.append(line)
                position = line_end
                continue

        character = text[position]
        line_start = character == "\n"
        if character == "\\":
            result.append(text[position : position + 2])
            line_start = text[position + 1 : position + 2] == "\n"
            position += 2
        elif character == "`":
            length = len(text) - position - len(text[position:].lstrip("`"))
            end = find_code_end(text, position + length, length)
            result.append(text[position:end])
            position = end
        elif text.startswith(MARKER, position):
            end = text.find(MARKER, position + len(MARKER))
            if end == -1:
                return "".join(result), False
            position = end + len(MARKER)
            position = drop_empty_line(text, position, result)
            line_start = not result or result[-1].endswith("\n")
        else:
            result.append(character)
            position += 1
    return "".join(result), True


def find_code_end(text, start, length):
    """Return where `code` with this many backticks ends, or `start` if it is not code."""
    paragraph_end = text.find("\n\n", start)
    paragraph_end = len(text) if paragraph_end == -1 else paragraph_end
    closing = re.compile(rf"(?<!`)`{{{length}}}(?!`)").search(text, start, paragraph_end)
    return closing.end() if closing else start


def drop_empty_line(text, position, result):
    """A line that held only a comment goes away completely, and does not split a paragraph."""
    line_before = "".join(result[-80:]).rpartition("\n")[2]
    rest = re.compile(r"[ \t]*\n").match(text, position)
    return rest.end() if rest and not line_before.strip() else position
