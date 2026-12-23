"""Spaces or a tab at the start of a line never make a code block, unlike in Obsidian.

They come along unseen when a text is copied, for example from a table. Only a ``` block and
`inline code` are code.
"""

from markdown_it.rules_block import list_block


def indentation_plugin(md):
    md.disable("code")
    md.block.ruler.at("list", find_list, {"alt": ["paragraph", "reference", "blockquote"]})


def find_list(state, start_line, end_line, silent):
    """Find a list, also when all of its lines are indented.

    The original rule measures the next item from the edge of the text around the list. Four
    spaces from there used to be code, so it takes such an item as more text of the item before.
    Here it is measured from the first item of the list.
    """
    columns = state.env.setdefault("list_columns", [])
    if not silent:
        columns.append(state.sCount[start_line])
        try:
            return list_block(state, start_line, end_line, silent)
        finally:
            columns.pop()

    list_indent = state.listIndent
    if columns and list_indent >= 0:
        state.listIndent = max(list_indent, columns[-1])
    try:
        return list_block(state, start_line, end_line, silent)
    finally:
        state.listIndent = list_indent
