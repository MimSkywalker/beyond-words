"""Mark phonetic text, such as /tʰ/ or [ˈsɪntæks], so that it gets its own font."""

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


def ipa_plugin(md):
    # Last: after bare URLs became links and all pieces of text were joined.
    md.core.ruler.push("ipa", mark_ipa)
    md.add_render_rule("ipa", render_ipa)


def is_ipa(text):
    # A normal letter with an accent can be stored as two characters. Join them first.
    text = unicodedata.normalize("NFC", text)
    return bool(IPA_CHARACTER.search(text)) and not ARABIC_SCRIPT.search(text)


def split_ipa(text):
    """Cut a text into pieces and tell for each piece whether it is phonetic."""
    pieces, position = [], 0
    for match in CANDIDATE.finditer(text):
        if is_ipa(match[0]):
            if match.start() > position:
                pieces.append((text[position : match.start()], False))
            pieces.append((match[0], True))
            position = match.end()
    if position < len(text):
        pieces.append((text[position:], False))
    return pieces


def ipa_html(text):
    return f'<span class="ipa" lang="und-fonipa" dir="ltr">{escapeHtml(text)}</span>'


def text_with_ipa_html(text):
    """Return a plain text as HTML, for texts that are not Markdown, such as captions."""
    return "".join(ipa_html(piece) if ipa else escapeHtml(piece) for piece, ipa in split_ipa(text))


def mark_ipa(state):
    for block in state.tokens:
        if block.type != "inline":
            continue
        children, skipped_level = [], 0
        for token in block.children:
            skipped_level += link_or_code_change(token)
            if token.type != "text" or skipped_level > 0:
                children.append(token)
                continue
            for piece, ipa in split_ipa(token.content):
                children.append(
                    Token("ipa" if ipa else "text", "", 0, content=piece, level=token.level)
                )
        block.children = children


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
