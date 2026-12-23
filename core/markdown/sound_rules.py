"""Sound rules with an environment, such as /b/ → [p] / __#.

The part after the "/" says where the change happens. Its signs also have a meaning in
Markdown: # starts a tag and __ makes bold. So the whole environment is taken as one piece of
phonetic text, before the other steps see it. Only an environment with a blank (_) counts.
"""

import re

from markdown_it.common.utils import escapeHtml

from .ipa import CANDIDATE, PLAIN, ipa_html, ipa_tokens, is_ipa, keep_order, split_ipa
from .latin import latin_html, mark_latin

PERSIAN = "\u0600-\u06ff\u0750-\u077f\u200c\ufb50-\ufdff\ufe70-\ufeff"
# On each side of the "/". No real rule is longer, and a very long line must not be slow.
LONGEST = 300

# The start of a rule, after each phonetic piece in it became this one character.
PIECE = "\ue000"
RULE_START = re.compile(
    rf"{PIECE}[\s*]*(?:[→←↔⟶⟵⟷⇒⇐⇔]|-+>)[\s*]*"
    rf"(?:{PIECE}[\s,;~∼≈=+±|*–—-]*)*{PIECE}[\s*]*$"
)

# Brackets are taken as a whole: [b], [+nasal], {C, #}, (C). A link or a footnote is not.
NOT_IN_GROUP = rf"\n`*$\\<{PERSIAN}"
GROUP = re.compile(
    rf"\[(?!\^)[^\[\]{NOT_IN_GROUP}]+\](?![(\[])"
    rf"|\{{[^{{}}{NOT_IN_GROUP}]+\}}"
    rf"|\([^(){NOT_IN_GROUP}]+\)"
)
STOP = re.compile(
    rf"[{PERSIAN}\n()\[\]{{}}«»“”\"`*$\\<]"
    # Highlighted and struck text, comments, images, footnotes, entities and addresses
    r"|==|~~|%%|!\[|\^\[|&#?\w+;|(?:https?|ftp)://"
    # The end of a sentence. A period inside a rule marks a syllable: V.__V
    r"|[.!?](?=[\s)\]}»”\"*]|$)"
    # A tag in Persian, but not a word boundary right before a Persian sign
    rf"|(?<!\S)#(?=[{PERSIAN}])(?=\w)"
)
NEXT_WORD = re.compile(r"\S*")
# Punctuation at the end belongs to the sentence and not to the rule.
SENTENCE_SIGNS = re.compile(r"(?:[\s,;:!?]|(?<=\s)[-–—/=|])+$")


def sound_rules_plugin(md):
    md.inline.add_terminator_char("/")
    md.inline.ruler.before("link", "environment", find_environment)


def find_environment(state, silent):
    if state.src[state.pos] != "/" or state.linkLevel:
        return False
    end = environment_end(state.src, state.pos, state.env["language"])
    if end is None:
        return False
    if not silent:
        state.push("ipa", "", 0).content = state.src[state.pos : end]
    state.pos = end
    return True


def environment_end(text, slash, language):
    """Return the end of the environment that starts at this slash, or None."""
    # This slash can also be the first mark of the next transcription: /t/ → [tʰ] /d/
    candidate = CANDIDATE.match(text, slash)
    if PLAIN.match(text, slash) or (candidate and is_ipa(candidate[0])):
        return None
    line_start = text.rfind("\n", 0, slash) + 1
    start = text[max(line_start, slash - LONGEST) : slash]
    pieces = split_ipa(start, language)
    if not RULE_START.search("".join(PIECE if ipa else piece for piece, ipa in pieces)):
        return None

    first = index = slash + 1
    while index < len(text):
        if index - first > LONGEST:
            return None
        if group := GROUP.match(text, index):
            if language != "fa" and has_word(group[0].strip("()")) and group[0][0] == "(":
                break
            index = group.end()
        elif STOP.match(text, index) or (language != "fa" and starts_with_word(text, first, index)):
            break
        else:
            index += 1
    # A dollar sign is the end of a syllable for some linguists, and starts a formula here.
    if text[index : index + 1] == "$":
        return None
    environment = SENTENCE_SIGNS.sub("", text[first:index])
    return first + len(environment) if "_" in environment else None


def starts_with_word(text, first, index):
    """Tell whether an English word starts here, because then the rule is over."""
    if text[index - 1] not in " \t/":
        return False
    word = NEXT_WORD.match(text, index)[0]
    # Before the blank, one small letter is a sound: s __. After it, it can be the word "a".
    is_sound = len(word) == 1 and "_" not in text[first:index]
    return has_word(word) and not is_sound


def has_word(text):
    if "_" in text or text.startswith(("[", "{")):
        return False
    return bool(re.search(r"[A-Za-z][a-z]|^[a-z]\W*$", text))


def text_with_ipa_html(text, language):
    """Return a plain text as HTML, for texts that are not Markdown, such as captions."""
    tokens, position = [], 0
    for match in re.finditer("/", text):
        slash = match.start()
        end = environment_end(text, slash, language) if slash >= position else None
        if end:
            tokens += ipa_tokens(split_ipa(text[position:slash], language))
            tokens += ipa_tokens([(text[slash:end], True)])
            position = end
    tokens += ipa_tokens(split_ipa(text[position:], language))
    show = {"ipa": ipa_html, "latin": latin_html, "text": escapeHtml}
    tokens = mark_latin(keep_order(tokens), language)
    return "".join(show[token.type](token.content) for token in tokens)
