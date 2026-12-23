"""Latin text in Persian text: expressions keep their order, and a word has only one font."""

import re

import pytest

from core.markdown import ImageReference, NoReferences, render_markdown

START, END = "\u2066", "\u2069"


class Finder(NoReferences):
    def find_image(self, name):
        return ImageReference("/media/a.png", caption="هجای (C)V(C) و واژهٔ ketāb")

    def find_link(self, title, warn):
        return "/fa/a/"


def html(text, language="fa"):
    """Return the HTML with <<>> around an expression and {} around a word in the other font."""
    result = render_markdown(text, language, Finder()).html.replace("\n", "")
    result = re.sub(r'<span class="latin">(.*?)</span>', r"{\1}", result)
    return result.replace(START, "<<").replace(END, ">>")


EXPRESSIONS = [
    "(C)V(C)",
    "(C)(C)V",
    "[+voice]",
    "[−voice, +son]",
    "{+a, b}",
    "*goed",
    "?goed",
    "*the cat sleep",
    "*S → NP (VP)",
    "+Past",
    "-ed",
    "un-",
    "-um-",
    "C#",
    "C++",
    "@name",
    "(C)V 12",
]


@pytest.mark.parametrize("text", EXPRESSIONS)
@pytest.mark.parametrize(
    "around",
    ["{}", "هجای {} است", "{}.", "{}،", "آیا {}؟", "({})", "«{}»", '"{}"', "{}\u200cها", "{}:"],
)
def test_expression_keeps_its_order(text, around):
    assert html(around.format(text)) == f"<p>{around.format(f'<<{text}>>')}</p>"


@pytest.mark.parametrize(
    "text",
    [
        "C1V",
        "CV(CC)",
        "CV(C)(C)",
        "NP[+wh]",
        "S → NP (VP)",
        "Chomsky (1957)",
        "cat *goed",
        "CVC.CV",
        "syntax",
        "(syntax)",
        "[C, V]",
        "{C, V}",
        "((syntax))",
        "(Chomsky, 1957).",
        "Mr. X.",
        "S → NP VP",
        "A/B",
        "50%",
        "(12)",
        "* + -",
        "really?",
        "yes!",
        # One bracket, or a bracket with Persian text in it
        "syntax)",
        "a) syntax",
        "(syntax یا نحو)",
        "(نحو یا syntax)",
        "syntax (نحو)",
        "syntax(نحو)",
        # A sign between a Latin and a Persian word
        "syntax/نحو",
        "نحو/syntax",
        "نحو-syntax",
        "syntax-نحو",
        "syntax+نحو",
        "– syntax –",
        "C → V / __#",
    ],
)
def test_normal_text_does_not_change(text):
    assert html(f"واژهٔ {text} است") == f"<p>واژهٔ {text} است</p>"


def test_escaped_star():
    assert html("واژهٔ \\*goed است") == "<p>واژهٔ <<*goed>> است</p>"


@pytest.mark.parametrize(
    ("text", "shown"),
    [
        ("*goed*", "<em>goed</em>"),
        ("*syntax* و **CV**", "<em>syntax</em> و <strong>CV</strong>"),
        ("**[+voice]** cat", "<strong><<[+voice]</strong> cat>>"),
        ("**(C)V(C)**", "<strong><<(C)V(C)>></strong>"),
        ("==[+voice]==", "<mark><<[+voice]>></mark>"),
        ("~~*goed~~", "<s><<*goed>></s>"),
        ("[syntax](/a)", '<a href="/a">syntax</a>'),
        ("[(C)V(C)](/a)", '<a href="/a"><<(C)V(C)>></a>'),
        ("*goed [cat](/a)", '<<*goed <a href="/a">cat>></a>'),
        ("[[syntax]]", '<a href="/fa/a/">syntax</a>'),
        ("[[a|*goed]]", '<a href="/fa/a/"><<*goed>></a>'),
        ("#CV", '<span class="tag" dir="auto">#CV</span>'),
        ("#ketāb", '<span class="tag" dir="auto">#ketāb</span>'),
        ("`(C)V(C) ketāb`", '<code dir="ltr">(C)V(C) ketāb</code>'),
        ("`<br>` *goed", '<code dir="ltr">&lt;br&gt;</code> <<*goed>>'),
        ("$(C)V(C)$", '<span class="math-inline" dir="ltr">(C)V(C)</span>'),
        ("*cat `x` goed", '<<*cat <code dir="ltr">x</code> goed>>'),
        # Raw HTML and addresses: left alone
        ("<b>(C)V(C)</b>", "<b>(C)V(C)</b>"),
        ("<code>ketāb</code>", "<code>ketāb</code>"),
        (
            "*goed https://example.com/ā/",
            '*goed <a href="https://example.com/%C4%81/">https://example.com/ā/</a>',
        ),
    ],
)
def test_other_markdown_still_works(text, shown):
    # nh3 can add nothing here, so the HTML is compared as it is.
    result = html(f"واژهٔ {text} است").replace(' target="_blank"', "")
    assert result == f"<p>واژهٔ {shown} است</p>"


def test_very_many_brackets_are_not_a_problem():
    text = "(" * 3000 + "*a" + ")" * 3000
    assert "<<*a>>" in html(text)


def test_footnote():
    result = html("هجای (C)V(C)[^1] است\n\n[^1]: صورت *goed")
    assert "هجای <<(C)V(C)>><sup" in result
    assert "صورت <<*goed>>" in result


def test_task_list_and_phonetic_text():
    assert html("- [x] *goed").endswith("> <<*goed>></li></ul>")
    result = html("CV(/t/) و /t/ → [tʰ] و *goed")
    # Without a letter in it, the last bracket would move.
    assert result.startswith("<p><<CV(<span")
    assert result.endswith("و <<*goed>></p>")
    # A sign between a letter and a transcription is not at an edge.
    assert "<<" not in html("واج C-/t/ است")


def test_list_with_persian_commas_is_marked_as_a_whole():
    assert html("CV، CVC، (C)V(C) است") == "<p><<CV>>، <<CVC>>، <<(C)V(C)>> است</p>"
    assert html("CV و (C)V(C)") == "<p>CV و <<(C)V(C)>></p>"
    assert html("CV، CVC است") == "<p>CV، CVC است</p>"


def test_every_line_is_on_its_own():
    assert html("*goed\ncat") == "<p><<*goed>><br>cat</p>"
    assert html("cat<br>*goed") == "<p>cat<br><<*goed>></p>"


WORDS = ["ketāb", "šir", "arkadaşıma", "Jiří", "café", "ketāb-hā", "ʿarabī", "ma'nā", "a\u0304b"]


@pytest.mark.parametrize("word", WORDS)
def test_word_with_a_missing_letter_gets_the_other_font(word):
    shown = html(f"واژهٔ {word}، «{word}» و cat")
    assert shown == f"<p>واژهٔ {{{word}}}، «{{{word}}}» و cat</p>"


def test_only_the_words_with_a_missing_letter_change():
    assert html("Kitabı arkadaşıma verdim") == "<p>{Kitabı} {arkadaşıma} verdim</p>"
    assert html("واژهٔ cat، well-known، x2، θ، ʿ و ۱۲") == (
        "<p>واژهٔ cat، well-known، x2، θ، ʿ و ۱۲</p>"
    )
    assert html("*ketāb* و **šir** و [ketāb](/a)") == (
        '<p><em>{ketāb}</em> و <strong>{šir}</strong> و <a href="/a">{ketāb}</a></p>'
    )
    assert html("صورت *ketābs") == "<p>صورت <<*{ketābs}>></p>"


def test_table_title_quote_and_caption():
    result = html("| (C)V(C) | ketāb |\n|---|---|\n| [+voice] | šir |")
    for cell in ["<th><<(C)V(C)>></th>", "<th>{ketāb}</th>", "<td><<[+voice]>></td>"]:
        assert cell in result
    assert "<td>{šir}</td>" in result
    assert "<<*goed>>" in html("> نقل\n> — *goed")
    assert "<figcaption>هجای <<(C)V(C)>> و واژهٔ {ketāb}</figcaption>" in html("![[a.png]]")
    assert "<figcaption>هجای (C)V(C) و واژهٔ ketāb</figcaption>" in html("![[a.png]]", "en")


def test_address_of_a_title_and_word_count_stay_the_same():
    result = render_markdown("## هجای (C)V(C) و ketāb", "fa")
    assert [entry["id"] for entry in result.toc] == ["هجای-cvc-و-ketāb"]
    assert result.toc[0]["title"] == f"هجای {START}(C)V(C){END} و ketāb"
    assert result.word_count == 4


@pytest.mark.parametrize("text", [*EXPRESSIONS, *WORDS])
def test_english_pages_do_not_change(text):
    shown = html(f"the {text} here", "en")
    assert "<<" not in shown
    assert 'class="latin"' not in shown
    assert "{" not in shown.replace(text, "")
