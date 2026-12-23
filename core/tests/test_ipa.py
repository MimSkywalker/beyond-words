"""Phonetic text with plain letters, and the order of transcriptions next to each other."""

import re

import pytest

from core.markdown import ImageReference, NoReferences, render_markdown

LANGUAGES = pytest.mark.parametrize("language", ["fa", "en"])
START, END = "\u2066", "\u2069"


class Captions(NoReferences):
    def __init__(self, caption):
        self.caption = caption

    def find_image(self, name):
        return ImageReference("/media/a.png", caption=self.caption)


def html(text, language="fa", references=None):
    """Return the HTML with {} around phonetic text and <<>> around a sequence."""
    result = render_markdown(text, language, references).html.replace("\n", "")
    result = re.sub(r'<span class="ipa" lang="und-fonipa" dir="ltr">(.*?)</span>', r"{\1}", result)
    return result.replace(START, "<<").replace(END, ">>")


@LANGUAGES
@pytest.mark.parametrize("text", ["/t/", "/s/", "[t]", "[x]"])
def test_one_letter_is_phonetic_in_both_languages(language, text):
    assert html(f"a {text}.", language) == f"<p>a {{{text}}}.</p>"
    assert html(f"({text})", language) == f"<p>({{{text}}})</p>"


@pytest.mark.parametrize("text", ["/kol/", "[dast]", "/or/"])
def test_one_word_is_phonetic_only_in_persian(text):
    assert html(f"واژهٔ {text}، «{text}»") == f"<p>واژهٔ {{{text}}}، «{{{text}}}»</p>"
    assert html(f"the word {text}", "en") == f"<p>the word {text}</p>"


@pytest.mark.parametrize(
    "text", ["/t/\u200cها", "/t/[^1]\n\n[^1]: b", "**/t/** a", "==/t/==", "- /t/", "*a* /t/"]
)
def test_marks_that_stand_alone(text):
    assert "{/t/}" in html(text)


@LANGUAGES
@pytest.mark.parametrize(
    "text",
    [
        "a/b/c",
        "و/t/",
        "واجِ/t/",
        "/t/ها",
        "1/t/",
        "/t/2",
        "۱/t/",
        "/t/۲",
        "//t/",
        "/t//",
        "/t//d/",
        "a[t]",
        "[t]ها",
        "[t]2",
        "[t]/",
        "**a**/t/",
        "/t/*a*",
        "`a`/t/",
        # Not one word in small letters
        "/T/",
        "[Dast]",
        "/a b/",
        "[a, b]",
        "/t2/",
        "//",
        "[]",
        # Addresses, links and footnotes
        "/fa/resume/",
        "./src/",
        "~/bin/",
        "c:/temp/",
        "https://example.com/a/",
        "https://example.com /fa/a/b",
        "[t](/a)",
        "[t](a b)",
        "[/t/](/a)",
        "[t]\n\n[t]: /a",
        "a[^t]\n\n[^t]: b",
        "[[t]]",
        # Code and math
        "`/t/`",
        "`[t]`",
        "```\n/t/ [t]\n```",
        "<code>/t/</code>",
        "$/t/$",
        "$$\n[t]\n$$",
        # Task boxes
        "- [x] a",
        "- [x]",
        "1. [x]",
        "- [ ] a",
        "> [!t]\n> a",
    ],
)
def test_these_stay_normal_text(language, text):
    assert "{" not in html(text, language)


@LANGUAGES
def test_phonetic_text_in_a_task(language):
    assert html("- [x] [x]", language).endswith("> {[x]}</li></ul>")


@LANGUAGES
@pytest.mark.parametrize(
    "sign", [" ", ",", " , ", "; ", " – ", " — ", "-", " → ", " ← ", " ↔ ", " ⇒ ", " ~ "]
)
def test_neighbors_are_one_sequence(language, sign):
    assert html(f"a /t/{sign}[tʰ] b", language) == f"<p>a <<{{/t/}}{sign}{{[tʰ]}}>> b</p>"


@LANGUAGES
@pytest.mark.parametrize(("sign", "shown"), [("=", "="), ("≠", "≠"), ("+", "+")])
def test_mathematical_signs_keep_a_sequence(language, sign, shown):
    assert html(f"/t/ {sign} /d/", language) == f"<p><<{{/t/}} {shown} {{/d/}}>></p>"


@LANGUAGES
def test_signs_with_a_meaning_in_html_keep_a_sequence(language):
    text = "/t/ > /d/ < /k/ / /ɡ/"
    assert html(text, language) == "<p><<{/t/} &gt; {/d/} &lt; {/k/} / {/ɡ/}>></p>"


@LANGUAGES
@pytest.mark.parametrize("between", ["، ", " و ", " and ", " `→` ", " $a$ ", " 1 ", "؛ "])
def test_words_and_the_persian_comma_end_a_sequence(language, between):
    assert "<<" not in html(f"/t/{between}/d/", language)
    result = html(f"/t/ , /d/{between}/k/ , /s/", language)
    assert result.startswith("<p><<{/t/} , {/d/}>>")
    assert result.endswith("<<{/k/} , {/s/}>></p>")


@LANGUAGES
def test_one_text_alone_needs_no_mark(language):
    assert "<<" not in html("a /t/ → b, (/d/)", language)


@LANGUAGES
def test_sequence_with_formatting_and_line_breaks(language):
    assert html("**/t/** → *[tʰ]*", language) == (
        "<p><strong><<{/t/}</strong> → <em>{[tʰ]}>></em></p>"
    )
    assert html("/t/ →\n[tʰ] , /d/", language) == "<p><<{/t/} →>><br><<{[tʰ]} , {/d/}>></p>"


@LANGUAGES
def test_sequence_in_a_title_does_not_change_its_address(language):
    (title,) = render_markdown("## /t/ → [tʰ]", language).toc
    assert title == {"id": "t-th", "title": f"{START}/t/ → [tʰ]{END}", "level": 2}


def test_caption_of_an_image():
    caption = Captions("واج /kol/ → [kʰol]")
    assert "<figcaption>واج <<{/kol/} → {[kʰol]}>></figcaption>" in html(
        "![[a.png]]", "fa", caption
    )
    caption = Captions("the word /kol/ , /t/")
    assert "<figcaption>the word /kol/ , {/t/}</figcaption>" in html("![[a.png]]", "en", caption)


@LANGUAGES
def test_marks_are_not_counted_as_words(language):
    assert render_markdown("a /t/ → [tʰ]", language).word_count == 3


RULES = ["/t/ → [tʰ] / #__", "/b/ → [p] / __#", "/n/ → [m] / __ [b]", "/d/ → ∅ / V__V"]
SHOWN = [
    "<<{/t/} → {[tʰ]} {/ #__}>>",
    "<<{/b/} → {[p]} {/ __#}>>",
    "<<{/n/} → {[m]} {/ __ [b]}>>",
    "<<{/d/} → {∅} {/ V__V}>>",
]


@LANGUAGES
@pytest.mark.parametrize(("rule", "shown"), list(zip(RULES, SHOWN, strict=True)))
@pytest.mark.parametrize(
    "around",
    [
        "{}",
        "واج {} است",
        "واج {}، است",
        "واج {}؛ است",
        "آیا {}؟",
        "واج {}. است",
        "{}.",
        "({})",
        "«{}»",
        "{}<br>واج",
        "{} , واج",
    ],
)
def test_sound_rule_with_its_environment(language, rule, shown, around):
    text = around.format(rule).replace("<br>", "\n")
    assert html(text, language) == f"<p>{around.format(shown)}</p>"


@LANGUAGES
def test_sound_rules_in_a_table_a_title_and_a_list(language):
    row = " | ".join(RULES)
    result = html(f"| {row} |\n|---|---|---|---|\n| {row} |", language)
    for shown in SHOWN:
        assert f"<th>{shown}</th>" in result
        assert f"<td>{shown}</td>" in result
    assert html(f"- {RULES[0]}", language) == f"<ul><li>{SHOWN[0]}</li></ul>"
    assert SHOWN[1] in html(f"## {RULES[1]}", language)


@LANGUAGES
@pytest.mark.parametrize(
    "environment",
    [
        "#__V",
        "#C__",
        "__#sk",
        "V__{C, #}",
        "__ [+nasal]",
        "[−voice, +son]__",
        "(C)__#",
        "V.__V",
        "σ__",
        "ə__ə",
        "s + __",
        "_",
        "___",
    ],
)
def test_forms_of_an_environment(language, environment):
    result = html(f"واج /t/ → [d] / {environment} است", language)
    assert result == f"<p>واج <<{{/t/}} → {{[d]}} {{/ {environment}}}>> است</p>"


@LANGUAGES
def test_other_starts_of_a_rule(language):
    assert "{∅} → {[j]} {/ V__V}" in html("∅ → [j] / V__V", language)
    assert "{/d/} → {Ø} {/ V__V}" in html("/d/ → Ø / V__V", language)
    assert "{/d/} → {/t/} {/ __#}" in html("/d/ → /t/ / __#", language)
    assert "{/d/} -&gt; {[t]} {/ __#}" in html("/d/ -> [t] / __#", language)
    assert html("**/t/ → [d] / __#**", language) == (
        "<p><strong><<{/t/} → {[d]} {/ __#}>></strong></p>"
    )


@LANGUAGES
def test_tags_and_bold_text_around_a_rule_still_work(language):
    rules = "/t/ → [tʰ] / #__ و /b/ → [p] / __#"
    text = f"__پررنگ__ #نحو {rules}، __پررنگ__ #نحو #syntax"
    bold, tag = "<strong>پررنگ</strong>", '<span class="tag" dir="auto">#{}</span>'
    assert html(text, language) == (
        f"<p>{bold} {tag.format('نحو')} {SHOWN[0]} و {SHOWN[1]}، "
        f"{bold} {tag.format('نحو')} {tag.format('syntax')}</p>"
    )
    # Persian tags right after a rule
    assert html(f"{RULES[0]} #نحو", language) == f"<p>{SHOWN[0]} {tag.format('نحو')}</p>"
    # A bold sentence with a rule in it
    assert html(f"__واج {RULES[0]} است__", language) == (
        f"<p><strong>واج {SHOWN[0]} است</strong></p>"
    )


@LANGUAGES
@pytest.mark.parametrize(
    ("after", "piece"),
    [
        ("`#__`", "<code"),
        ("[پیوند](/a)", '<a href="/a"'),
        ("$x_1$", "math-inline"),
        ("==مهم==", "<mark>"),
        ("**مهم**", "<strong>"),
        ("https://example.com/a_b", '<a href="https://example.com/a_b"'),
        ("[^1]\n\n[^1]: a", "footnote-ref"),
    ],
)
def test_other_markdown_after_a_rule_still_works(language, after, piece):
    # A formula right after the rule cannot be told from the sign for the end of a syllable.
    between = " و " if after.startswith("$") else " "
    result = html(f"{RULES[1]}{between}{after}", language)
    assert SHOWN[1] in result
    assert piece in result


@LANGUAGES
@pytest.mark.parametrize(
    "text",
    [
        # No rule before the slash
        "a → b / __#",
        "/t/ , [d] / __#",
        "/t/ [d] / __#",
        "C → V / __#",
        "[+voice] → [-voice] / __#",
        "`/t/ → [d]` / __#",
        "[/t/ → [d] / __#](/a)",
        "/t/ → [d]\n/ __#",
        # No blank after it
        "/t/ → [d] / #",
        "/t/ → [d] / در آغاز __#",
        "/t/ → [d] / \\_\\_",
        # Perhaps a formula
        "/t/ → [d] / __$",
        "/t/ → [d] / " + "V" * 400 + "__",
    ],
)
def test_forms_that_cannot_be_recognized_stay_as_they_are(language, text):
    assert "{/ " not in html(text, language)


def test_english_words_after_a_rule_are_not_a_part_of_it():
    assert html("Here /t/ → [d] / V__V in American English, __always__.", "en") == (
        "<p>Here <<{/t/} → {[d]} {/ V__V}>> in American English, <strong>always</strong>.</p>"
    )
    assert "{/ __#}>> (word-finally)" in html("/t/ → [d] / __# (word-finally)", "en")
    assert html("/t/ → [d] / __ a", "en") == "<p><<{/t/} → {[d]} {/ __}>> a</p>"


def test_latin_words_after_a_rule_belong_to_it_in_persian():
    assert "{/ __# (word-finally)}>> است" in html("/t/ → [d] / __# (word-finally) است")


def test_sound_rule_in_a_caption():
    caption = Captions("قاعدهٔ /b/ → [p] / __# در فارسی، /t/ → [tʰ] / #__")
    assert f"<figcaption>قاعدهٔ {SHOWN[1]} در فارسی، {SHOWN[0]}</figcaption>" in html(
        "![[a.png]]", "fa", caption
    )
