"""Latin text inside Persian text: its order, and one font for every word.

A browser puts a sign at the edge of a Latin expression on the wrong side in a Persian line, so
(C)V(C) looks like V(C)(C) and *goed like goed*. And Shabnam has only the letters A to Z, so a
word such as ketāb would be drawn in two fonts.
"""

import re
import unicodedata

from markdown_it.common.utils import escapeHtml
from markdown_it.token import Token

from .ipa import ARABIC_SCRIPT, BREAKS, END, FORMATTING, START, link_or_code_change

# Every token becomes text, and what is not text becomes one of these two characters.
OBJECT = "\ufffc"  # code, a formula, a tag, phonetic text or an image, with an order of its own
UNKNOWN = "\ufffd"  # raw HTML or a bare address: the text around it stays as it is
ISOLATES = re.compile(f"[{START}{END}]")
LINE_BREAK = re.compile(r"<br\b", re.IGNORECASE)
TASK_BOX = re.compile(r"<input\b", re.IGNORECASE)

# A Persian word or a new line ends the influence of a Latin text on the text around it. Persian
# digits and punctuation do not: a browser joins CV and CVC with only a Persian comma between them.
PERSIAN_SIGN = ARABIC_SCRIPT
PERSIAN_WORD = re.compile(
    "[\n\u0590-\u05ff]"
    "|(?![\u060c\u061b\u061f\u066a-\u066c\u06d4\u06f0-\u06f9])" + ARABIC_SCRIPT.pattern
)

BRACKETS = {"(": ")", "[": "]", "{": "}"}
# A question mark at the end belongs to the sentence. At the start it marks a doubtful form.
END_SIGNS = "*#%+-−±=~_^@"
START_SIGNS = f"{END_SIGNS}?"

BASE_LETTER = "A-Za-z\u00aa\u00ba\u00c0-\u00d6\u00d8-\u00f6\u00f8-\u02af\u1e00-\u1eff"
WORD_PART = f"[0-9{BASE_LETTER}\u02b0-\u02ff\u0300-\u036f]+"
WORD = re.compile(f"{WORD_PART}(?:[-'’\u2010\u2011]{WORD_PART})*")
PLAIN_WORD = re.compile("[-'’\u2010\u2011A-Za-z0-9]+")


def latin_plugin(md):
    # After the phonetic text is found, because that has its own order and font.
    md.core.ruler.after("ipa", "latin", mark_blocks)
    md.add_render_rule("latin", render_latin)


def mark_blocks(state):
    for block in state.tokens:
        if block.type == "inline":
            block.children = mark_latin(block.children, state.env["language"])


def mark_latin(tokens, language):
    if language != "fa":
        return tokens
    keep_typed_order(tokens)
    return mark_words(tokens)


def keep_typed_order(tokens):
    """Put Latin expressions between the two invisible characters of a sequence."""
    text, places = flatten(tokens)
    inserts = []
    position = 0
    for match in [*PERSIAN_WORD.finditer(text), None]:
        end = match.start() if match else len(text)
        for first, last in find_expressions(text, position, end):
            inserts += [(places[first], START), (places[last - 1], END)]
        position = match.end() if match else end
    # From the end, so that the places before stay correct.
    for (index, offset), mark in reversed(inserts):
        content = tokens[index].content
        offset += mark == END
        tokens[index].content = content[:offset] + mark + content[offset:]


def flatten(tokens):
    """Return the text of all tokens, and for each character its token and its place there."""
    text, places, in_address = [], [], False
    for index, token in enumerate(tokens):
        if token.type in ("link_open", "link_close"):
            in_address = token.nesting == 1 and token.info == "auto"
            continue
        if token.type.startswith(FORMATTING):
            continue
        if token.type == "text" and not in_address:
            content = ISOLATES.sub(OBJECT, token.content)
        elif token.type in BREAKS or is_html(token, LINE_BREAK):
            content = "\n"
        elif in_address or (token.type == "html_inline" and not is_html(token, TASK_BOX)):
            content = UNKNOWN
        else:
            content = OBJECT
        text.append(content)
        places += [(index, offset) for offset in range(len(content))]
    return "".join(text), places


def is_html(token, pattern):
    return token.type == "html_inline" and bool(pattern.match(token.content))


def find_expressions(text, start, end):
    """Return the Latin expressions between two Persian words, if one of them needs help."""
    if UNKNOWN in text[start:end]:
        return []
    found, is_needed = [], False
    position = start
    for match in [*PERSIAN_SIGN.finditer(text, start, end), None]:
        stop = match.start() if match else end
        if run := latin_run(text, position, stop):
            pairs = bracket_pairs(text, *run)
            first, last = find_edges(text, *run, pairs)
            is_needed |= needs_help(text, first, last, pairs)
            found.append((first, last))
        position = match.end() if match else stop
    # Without a Persian word between them, a browser joins Latin texts. So it is all or nothing.
    return found if is_needed else []


def latin_run(text, start, end):
    """Return the part that a browser already shows from left to right, with what touches it."""
    first = next((index for index in range(start, end) if is_letter(text[index])), None)
    if first is None:
        return None
    last = next(index for index in range(end, first, -1) if is_letter_or_digit(text[index - 1]))
    while first > start and not text[first - 1].isspace():
        first -= 1
    while last < end and not text[last].isspace():
        last += 1
    return first, last


def is_letter(character):
    return unicodedata.bidirectional(character) == "L"


def is_letter_or_digit(character):
    return unicodedata.bidirectional(character) in ("L", "EN", "NSM")


def bracket_pairs(text, start, end):
    """Return the place of the partner for every bracket that has one."""
    pairs, open_brackets = {}, []
    for index in range(start, end):
        if text[index] in BRACKETS:
            open_brackets.append(index)
        elif open_brackets and text[index] == BRACKETS[text[open_brackets[-1]]]:
            partner = open_brackets.pop()
            pairs |= {partner: index, index: partner}
    return pairs


def find_edges(text, start, end, pairs):
    """Leave out the punctuation of the sentence and the brackets around the expression."""
    with_brackets = None
    while True:
        if not is_edge(text, start, start - 1, START_SIGNS, pairs):
            start += 1
        elif not is_edge(text, end - 1, end, END_SIGNS, pairs):
            end -= 1
        elif pairs.get(start) == end - 1:
            # (syntax) is a word in normal brackets, but in [+voice] they are a part of it.
            if text[start] != "(" and not with_brackets:
                with_brackets = start, end
            start, end = start + 1, end - 1
        elif with_brackets and needs_help(text, start, end, pairs):
            return with_brackets
        else:
            return start, end


def is_edge(text, index, outside, signs, pairs):
    """Tell whether the character at an edge belongs to the expression."""
    character = text[index]
    if is_letter_or_digit(character) or index in pairs:
        return True
    # A sign can also join two words, one Latin and one Persian.
    neighbor = text[outside] if 0 <= outside < len(text) else " "
    is_joined = neighbor == OBJECT or unicodedata.category(neighbor)[0] in "LMN"
    return character in signs and not is_joined


def needs_help(text, start, end, pairs):
    """Tell whether a browser puts the first or the last character on the wrong side."""
    if not is_letter_or_digit(text[start]):
        return True
    if is_letter_or_digit(text[end - 1]):
        return False
    # A bracket that opens after a Latin letter is already in its place: CV(C)
    partner = pairs.get(end - 1, start)
    has_letter_before = any(map(is_letter, text[start:partner]))
    return not (has_letter_before and any(map(is_letter_or_digit, text[partner:end])))


def mark_words(tokens):
    """Make a token of its own for every word with a letter that Shabnam does not have."""
    result, code_level, in_address = [], 0, False
    for token in tokens:
        if token.type == "html_inline":
            code_level += link_or_code_change(token)
        elif token.type in ("link_open", "link_close"):
            in_address = token.nesting == 1 and token.info == "auto"
        if token.type != "text" or code_level > 0 or in_address:
            result.append(token)
            continue
        position = 0
        for match in WORD.finditer(token.content):
            if PLAIN_WORD.fullmatch(match[0]) or not re.search(f"[{BASE_LETTER}]", match[0]):
                continue
            result += pieces(token, ("text", position, match.start()), ("latin", *match.span()))
            position = match.end()
        result += pieces(token, ("text", position, len(token.content)))
    return result


def pieces(token, *parts):
    return [
        Token(kind, "", 0, content=token.content[start:end], level=token.level)
        for kind, start, end in parts
        if start < end
    ]


def latin_html(text):
    return f'<span class="latin">{escapeHtml(text)}</span>'


def render_latin(self, tokens, index, options, env):
    return latin_html(tokens[index].content)
