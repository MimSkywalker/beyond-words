"""Mark phonetic text, such as /tʰ/ or [ˈsɪntæks], so that it gets its own font.

Neighbors such as /t/ → [tʰ] also keep the order in which they were typed. In a Persian line
they would otherwise run from right to left, and the arrow would say the opposite.
"""

import re
import unicodedata

from markdown_it.common.utils import escapeHtml
from markdown_it.token import Token

CANDIDATE = re.compile(
    r"(?<![A-Za-z0-9/:])/(?![\s/])[^/\n]+(?<!\s)/(?![A-Za-z0-9/])"  # /phonemes/
    r"|\[[^\[\]\n]+\]"  # [sounds]
)
# Letters that also exist in normal alphabets: ash, c-cedilla, eth, o-slash, the nasal
# vowels, h-bar, eng, oe, beta, theta, chi. Then the tie bar and the tone marks.
SHARED_LETTERS = "\u00e6\u00e7\u00f0\u00f8\u00e3\u00f5\u1ebd\u0129\u0169\u0127\u014b\u0153"
SHARED_LETTERS += "\u03b2\u03b8\u03c7"
IPA_CHARACTER = re.compile(
    f"[{SHARED_LETTERS}\u203f"
    "\u0250-\u02ff"  # IPA letters and modifiers
    "\u0300-\u036f"  # combining marks
    "\u01c0-\u01c3"  # clicks
    "\u1d00-\u1dff"  # phonetic extensions
    "\ua700-\ua71f]"  # tone marks
)
ARABIC_SCRIPT = re.compile("[\u0600-\u06ff\u0750-\u077f\ufb50-\ufdff\ufe70-\ufeff]")

# Plain letters are phonetic only if the marks stand alone: /t/ and [dast], but not a/b/c or
# /fa/resume/. The vowel marks of Persian belong to the letter before them. The other signs
# are for addresses such as ./src/ and for links that lead nowhere, such as [a](b).
PLAIN = re.compile(
    r"(?<![\w\u064b-\u065f/:.~\\])/[a-z]+/(?![\w/])"
    r"|(?<![\w\u064b-\u065f/])\[[a-z]+\](?![\w/(])"
)
ONE_LETTER = 3  # with its two marks
# The sign for "no sound". Many people type the Danish letter instead, which counts only next
# to an arrow.
ZERO = re.compile(r"∅|(?<=[→⇒]\s)Ø(?!\w)|(?<!\w)Ø(?=\s?[→⇒])")

# Between two transcriptions, these keep them in one sequence. A Persian comma does not.
SEPARATOR = re.compile(r"[\s,;–—\-→←↔⟶⟵⟷⇒⇐⇔~∼≈=≠+±<>/|]*")
FORMATTING = ("strong_", "em_", "s_", "mark_")
BREAKS = ("softbreak", "hardbreak")
# Two invisible characters. Everything between them goes from left to right, and the text
# around does not notice it. Unlike a <span>, they can start in bold and end outside of it.
START, END = "\u2066", "\u2069"


def ipa_plugin(md):
    # Last: after bare URLs became links and all pieces of text were joined.
    md.core.ruler.push("ipa", mark_ipa)
    md.add_render_rule("ipa", render_ipa)


def is_ipa(text):
    # A normal letter with an accent can be stored as two characters. Join them first.
    text = unicodedata.normalize("NFC", text)
    return bool(IPA_CHARACTER.search(text)) and not ARABIC_SCRIPT.search(text)


def split_ipa(text, language, before=" ", after=" "):
    """Cut a text into pieces and tell for each piece whether it is phonetic.

    "before" and "after" are the characters around the text, for example in bold.
    """
    line = f"{before}{text}{after}"
    found = {match.span() for match in CANDIDATE.finditer(text) if is_ipa(match[0])}
    found |= {
        (match.start() - 1, match.end() - 1)
        for match in PLAIN.finditer(line)
        # English has too many normal words between these marks.
        if language == "fa" or len(match[0]) == ONE_LETTER
    }
    found |= {match.span() for match in ZERO.finditer(text)}
    pieces, position = [], 0
    for start, end in sorted(found):
        # A mark can belong to only one of them, and never to the text around.
        if start < position or end > len(text):
            continue
        if start > position:
            pieces.append((text[position:start], False))
        pieces.append((text[start:end], True))
        position = end
    if position < len(text):
        pieces.append((text[position:], False))
    return pieces


def ipa_html(text):
    return f'<span class="ipa" lang="und-fonipa" dir="ltr">{escapeHtml(text)}</span>'


def ipa_tokens(pieces, level=0):
    return [
        Token("ipa" if ipa else "text", "", 0, content=text, level=level) for text, ipa in pieces
    ]


def mark_ipa(state):
    language = state.env["language"]
    for number, block in enumerate(state.tokens):
        if block.type != "inline":
            continue
        children, skipped_level = [], 0
        for index, token in enumerate(block.children):
            skipped_level += link_or_code_change(token)
            is_box = index == 0 and is_task_box(state.tokens, number)
            if token.type != "text" or skipped_level > 0 or is_box:
                children.append(token)
                continue
            before = neighbor(reversed(block.children[:index]), -1)
            after = neighbor(block.children[index + 1 :], 0)
            pieces = split_ipa(token.content, language, before, after)
            children.extend(ipa_tokens(pieces, token.level))
        block.children = keep_order(children)


def is_task_box(tokens, number):
    """Tell whether a list item is only a box, which the plugin for task lists leaves alone."""
    return tokens[number].content == "[x]" and tokens[number - 2].type == "list_item_open"


def neighbor(tokens, position):
    """Return the nearest character that a visitor sees next to a piece of text."""
    for token in tokens:
        if token.type == "ipa":
            # The environment of a sound rule. Its slash is not a part of the text before it.
            break
        if token.content and token.type != "html_inline":
            return token.content[position]
        if token.type != "text" and not token.type.startswith((*FORMATTING, "link_")):
            break
    return " "


def keep_order(tokens):
    """Put every sequence of phonetic texts between the two invisible characters."""
    starts, ends, inner_breaks = set(), set(), set()
    previous, breaks = None, []
    for index, token in enumerate(tokens):
        if token.type == "ipa":
            if previous is not None:
                starts.add(previous)
                ends.add(index)
                inner_breaks.update(breaks)
            previous, breaks = index, []
        elif token.type in BREAKS:
            breaks.append(index)
        elif not (
            token.type.startswith(FORMATTING)
            or (token.type == "text" and SEPARATOR.fullmatch(token.content))
        ):
            previous = None

    # A text in the middle of a sequence is both a start and an end, and needs nothing.
    # The characters work only inside one line, so a new line starts again.
    before = dict.fromkeys(starts - ends, START) | dict.fromkeys(inner_breaks, END)
    after = dict.fromkeys(ends - starts, END) | dict.fromkeys(inner_breaks, START)
    result = []
    for index, token in enumerate(tokens):
        if index in before:
            result.append(Token("text", "", 0, content=before[index], level=token.level))
        result.append(token)
        if index in after:
            result.append(Token("text", "", 0, content=after[index], level=token.level))
    return result


def link_or_code_change(token):
    """Return 1 at the start of a link or raw HTML code, -1 at its end, and 0 elsewhere."""
    if token.type in ("link_open", "link_close"):
        return token.nesting
    if token.type == "html_inline":
        if re.match(r"<(?:a|code|kbd|pre)\b", token.content, re.IGNORECASE):
            return 1
        if re.match(r"</(?:a|code|kbd|pre)\b", token.content, re.IGNORECASE):
            return -1
    return 0


def render_ipa(self, tokens, index, options, env):
    return ipa_html(tokens[index].content)
