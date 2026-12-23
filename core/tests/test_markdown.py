import re

import pytest

from core.markdown import ImageReference, NoReferences, render_markdown
from core.markdown.callouts import KINDS, TYPES
from core.markdown.engine import WORDS_PER_MINUTE

IPA = '<span class="ipa" lang="und-fonipa" dir="ltr">{}</span>'


class Finder(NoReferences):
    links = {"نحو": "/fa/syntax/", "C# basics": "/fa/c-sharp/"}
    images = {
        "wave.png": ImageReference("/media/wave.png", 800, 400, "Alt", "موج /tʰ/"),
        "plain.png": ImageReference("/media/plain.png"),
    }

    def find_link(self, title, warn):
        return self.links.get(title)

    def find_image(self, name):
        return self.images.get(name)


def render(text, language="fa"):
    return render_markdown(text, language, Finder())


def html(text, language="fa"):
    return render(text, language).html.strip()


def warnings(text):
    return [str(warning) for warning in render(text).warnings]


@pytest.mark.parametrize("text", [None, "", " \n "])
def test_empty_text_has_no_result(text):
    result = render(text)
    assert (result.html, result.toc, result.word_count, result.reading_time) == ("", [], None, None)
    assert (result.has_math, result.has_mermaid, result.warnings) == (False, False, [])


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("**a** *b* ~~c~~", "<p><strong>a</strong> <em>b</em> <s>c</s></p>"),
        ("خط ۱\nخط ۲", "<p>خط ۱<br>\nخط ۲</p>"),
        ("[a](/b)", '<p><a href="/b">a</a></p>'),
        ("see https://a.org/x", '<p>see <a href="https://a.org/x">https://a.org/x</a></p>'),
        ("a.org and me@a.org", "<p>a.org and me@a.org</p>"),
        ("> نقل", "<blockquote>\n<p>نقل</p>\n</blockquote>"),
        ("---", "<hr>"),
        ("`a<b`", '<p><code dir="ltr">a&lt;b</code></p>'),
        ("```py\na<b\n```", '<pre dir="ltr"><code>a&lt;b\n</code></pre>'),
        ("H<sub>2</sub>O", "<p>H<sub>2</sub>O</p>"),
        ("---\ntags: x\n---\nمتن", "<p>متن</p>"),
    ],
)
def test_basic_markdown(text, expected):
    assert html(text) == expected


CODE = '<pre dir="ltr"><code>{}</code></pre>'


@pytest.mark.parametrize("indent", ["\t", "    ", "\t\t", " \t "])
def test_indented_image_code_is_an_image(indent):
    # A tab comes along when the code is copied from the image list with the mouse.
    result = html(f"{indent}![[wave.png]]")
    assert result == html("![[wave.png]]")
    assert result.startswith("<figure>")


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("\tمتن", "<p>متن</p>"),
        ("    متن", "<p>متن</p>"),
        ("یک\n\n    دو **مهم**\n\nسه", "<p>یک</p><p>دو <strong>مهم</strong></p><p>سه</p>"),
        ("\t## Verb", '<h2 id="verb">Verb</h2>'),
        ("\t> نقل", "<blockquote><p>نقل</p></blockquote>"),
        # Only the signs of code make code, also when they are indented.
        ("```\n    a\n\tb\n```", CODE.format("    a\n\tb\n")),
        ("\t```\n\ta\n\t```", CODE.format("a\n")),
        ("\t`a`", '<p><code dir="ltr">a</code></p>'),
    ],
)
def test_indentation_never_makes_code(text, expected):
    assert html(text).replace(">\n<", "><").strip() == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("- a\n    - b\n        - c\n- d", "a(b(c))d"),
        ("- a\n\t- b\n\t\t- c\n- d", "a(b(c))d"),
        ("1. a\n    1. b\n2. c", "a(b)c"),
        # A list with every line indented.
        ("\t- a\n\t- b", "ab"),
        ("    1. a\n    2. b", "ab"),
        ("\t- a\n\t\t- b\n\t\t- c\n\t- d", "a(bc)d"),
        ("- a\n\n\t\t- b\n\t\t- c", "a(bc)"),
        # Only the first line is indented, as after copying from a table.
        ("\t- a\n- b", "ab"),
    ],
)
def test_nested_and_indented_lists(text, expected):
    result = re.sub(r"</?p>|\s", "", html(text))
    result = re.sub(r"^<[uo]l>|</[uo]l>$|</?li>", "", result)
    assert re.sub(r"<[uo]l>", "(", re.sub(r"</[uo]l>", ")", result)) == expected


def test_content_inside_a_list_item():
    text = "1. یک\n\n    دو\n\n    ```\n    a\n      b\n    ```\n\n    ![[wave.png]]\n2. سه"
    result = html(text)
    assert result.count("<ol>") == 1
    assert result.count("<li>") == 2
    first = result.partition("</li>")[0]
    assert "<p>دو</p>" in first
    assert CODE.format("a\n  b\n") in first
    assert "<figure>" in first


def test_table_keeps_the_alignment():
    result = html("| a | b |\n|:-:|---|\n| c | d |")
    assert '<th style="text-align:center">a</th>' in result
    assert "<td>d</td>" in result


def test_task_list_boxes_cannot_be_changed():
    result = html("- [ ] a\n- [x] b")
    assert '<ul class="contains-task-list">' in result
    assert '<input disabled="" type="checkbox"> a' in result
    assert '<input checked="checked" disabled="" type="checkbox"> b' in result


def test_footnotes_use_the_digits_of_the_language():
    text = "متن[^x]\n\n[^x]: پانویس"
    assert '<a href="#fn1" id="fnref1">۱</a>' in html(text)
    assert '<a href="#fn1" id="fnref1">1</a>' in html(text, "en")
    assert '<li id="fn1" class="footnote-item"><p>پانویس' in html(text)
    assert 'aria-label="بازگشت به متن"' in html(text)
    twice = html("a[^x] b[^x]\n\n[^x]: c")
    assert 'href="#fnref1"' in twice and 'href="#fnref1:1"' in twice


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("a ==b **c**== d", "a <mark>b <strong>c</strong></mark> d"),
        ("**a ==b== c**", "<strong>a <mark>b</mark> c</strong>"),
        ("a = b === c", "a = b === c"),
        ("a == b", "a == b"),
        # Not closed. The invisible characters keep the signs before the letter.
        ("==a", "\u2066==a\u2069"),
        ("[==a==](/b)", '<a href="/b"><mark>a</mark></a>'),
    ],
)
def test_highlight(text, expected):
    assert html(text) == f"<p>{expected}</p>"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("a%%b%%c", "<p>ac</p>"),
        ("a\n%%b%%\nc", "<p>a<br>\nc</p>"),
        ("a\n\n%%\nb\n\n```\nc\n%%\n\nd", "<p>a</p>\n<p>d</p>"),
        ("`%%a%%`", '<p><code dir="ltr">%%a%%</code></p>'),
        ("``a ` %%b%%``", '<p><code dir="ltr">a ` %%b%%</code></p>'),
        ("` %%a%%", "<p>`</p>"),
        ("```\n%%a%%\n```", '<pre dir="ltr"><code>%%a%%\n</code></pre>'),
        ("~~~\n%%a%%\n```\n~~~", '<pre dir="ltr"><code>%%a%%\n```\n</code></pre>'),
        (r"\%% a", "<p>%% a</p>"),
        ("100% a", "<p>100% a</p>"),
    ],
)
def test_comments_are_removed(text, expected):
    assert html(text) == expected
    assert warnings(text) == []


def test_comment_that_is_not_closed_hides_the_rest_and_warns():
    assert html("a %%secret\n\nb") == "<p>a</p>"
    assert len(warnings("a %%secret\n\nb")) == 1


def test_callout():
    assert html("> [!warning] عنوان **مهم**\n> متن\n> - الف") == (
        '<div class="callout callout-warning">\n'
        '<p class="callout-title">عنوان <strong>مهم</strong></p>\n'
        '<div class="callout-body">\n<p>متن</p>\n<ul>\n<li>الف</li>\n</ul>\n</div>\n</div>'
    )


def test_folding_callouts():
    closed = html("> [!note]- a\n> b")
    assert closed.startswith('<details class="callout callout-note">\n<summary class="callout-ti')
    assert '<details class="callout callout-note" open="">' in html("> [!note]+ a\n> b")


def test_callout_title_is_translated_when_it_is_missing():
    assert '<p class="callout-title">هشدار</p>' in html("> [!WARNING]\n> متن")
    assert '<p class="callout-title">Warning</p>' in html("> [!WARNING]\n> text", "en")
    # An unknown type looks like a note, and keeps its name.
    assert html("> [!grammar]") == (
        '<div class="callout callout-note">\n<p class="callout-title">Grammar</p>\n</div>'
    )


@pytest.mark.parametrize("name", TYPES)
def test_every_callout_type_has_its_look_and_persian_title(name):
    result = html(f"> [!{name}]\n> متن")
    assert TYPES[name][0] in KINDS
    assert f'class="callout callout-{TYPES[name][0]}"' in result
    title = result.partition('callout-title">')[2].partition("<")[0]
    assert title and not title.isascii()


def test_callouts_can_be_nested():
    result = html("> [!note] a\n> b\n>\n> > [!tip] c\n> > d\n\n> e")
    assert result.count('class="callout-body"') == 2
    assert result.endswith("<blockquote>\n<p>e</p>\n</blockquote>")


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("[[نحو]]", '<a href="/fa/syntax/">نحو</a>'),
        ("[[ نحو ]]", '<a href="/fa/syntax/">نحو</a>'),
        ("[[نحو|متن]]", '<a href="/fa/syntax/">متن</a>'),
        ("[[نحو#تیتر]]", '<a href="/fa/syntax/">نحو</a>'),
        ("[[نحو#تیتر|متن]]", '<a href="/fa/syntax/">متن</a>'),
        ("[[C# basics]]", '<a href="/fa/c-sharp/">C# basics</a>'),
        ("![[نحو]]", '<a href="/fa/syntax/">نحو</a>'),
        ("![[نحو#تیتر|متن]]", '<a href="/fa/syntax/">متن</a>'),
        ("**[[نحو]]**", '<strong><a href="/fa/syntax/">نحو</a></strong>'),
        # Not found: plain text.
        ("[[صرف]]", "صرف"),
        ("[[صرف|متن]]", "متن"),
        ("[[صرف#تیتر]]", "صرف"),
        ("[[صرف#تیتر|متن]]", "متن"),
        ("![[صرف]]", "صرف"),
        ("![[صرف#تیتر|متن]]", "متن"),
        ("[[#تیتر]]", "تیتر"),
        ("[[a [B]]]", "a [B]"),
        ("[[a [B] c]] [[a]b]]", "a [B] c a]b"),
        ("[[<b>x]]", "&lt;b&gt;x"),
        ("a [[ ]][[]] b", "a  b"),
        # A link cannot be inside a link. In Markdown the inner one wins.
        ("[a [[نحو]]](/b)", '[a <a href="/fa/syntax/">نحو</a>](/b)'),
        ('<a href="/b">a [[نحو]]</a>', '<a href="/b">a نحو</a>'),
        # Not closed, so not a link.
        ("[[a", "[[a"),
        ("[[a [[نحو]]", '[[a <a href="/fa/syntax/">نحو</a>'),
        ("`[[نحو]]`", '<code dir="ltr">[[نحو]]</code>'),
    ],
)
def test_wikilinks(text, expected):
    assert html(text) == f"<p>{expected}</p>"


@pytest.mark.parametrize(
    ("cell", "expected"),
    [
        (r"[[نحو\|متن]]", '<a href="/fa/syntax/">متن</a>'),
        (r"[[نحو#تیتر\|متن]]", '<a href="/fa/syntax/">متن</a>'),
        (r"[[صرف\|متن]]", "متن"),
        (r"![[نحو\|متن]]", '<a href="/fa/syntax/">متن</a>'),
        (
            r"![[plain.png\|300]]",
            '<img src="/media/plain.png" alt="" loading="lazy" width="300">',
        ),
        (
            r"![[wave.png\|متن\|300]]",
            '<img src="/media/wave.png" alt="متن" loading="lazy" width="300" height="150">',
        ),
    ],
)
def test_escaped_pipe_works_in_a_table_and_outside(cell, expected):
    table = html(f"| a | b |\n|---|---|\n| {cell} | c |")
    assert f"<td>{expected}</td>\n<td>c</td>" in table
    assert html(f"x {cell}") == f"<p>x {expected}</p>"


def test_image_on_its_own_line_is_a_figure_with_a_caption():
    assert html("![[wave.png|300]]") == (
        '<figure><img src="/media/wave.png" alt="Alt" loading="lazy" width="300" height="150">'
        f"<figcaption>موج {IPA.format('/tʰ/')}</figcaption></figure>"
    )
    assert html("![[plain.png]]\n![[plain.png]]").count("<figure>") == 2
    assert "figcaption" not in html("![[plain.png]]")


@pytest.mark.parametrize(
    ("embed", "expected"),
    [
        ("![[wave.png]]", 'alt="Alt" loading="lazy" width="800" height="400"'),
        ("![[folder/wave.png|100x90]]", 'alt="Alt" loading="lazy" width="100" height="90"'),
        ('![[wave.png|a "b"]]', 'alt="a &quot;b&quot;" loading="lazy" width="800" height="400"'),
    ],
)
def test_image_inside_a_sentence(embed, expected):
    assert html(f"متن {embed}") == f'<p>متن <img src="/media/wave.png" {expected}></p>'


def test_missing_image_shows_nothing_and_warns_once():
    text = "![[lost.png|300]]\n\n![[lost.png]]"
    assert html(text) == ""
    assert html("a ![[lost.png]]") == "<p>a </p>"
    assert len(warnings(text)) == 1
    assert "lost.png" in warnings(text)[0]


@pytest.mark.parametrize(
    "text",
    [
        "![a](https://example.com/a.png)",
        "![a](//example.com/a.png)",
        r'<img src="/\example.com/a.png">',
        '<img src="https://example.com/a.png" alt="a>b">',
        '<img src="/&#9;/example.com/a.png">',
        '<img src="/&#10;/example.com/a.png">',
        '<img src="&#1;//example.com/a.png">',
        '<img src=" //example.com/a.png">',
        '<img src="example.com/a.png">',
    ],
)
def test_image_from_another_site_is_not_shown(text):
    assert "<img" not in html(text)
    assert len(warnings(text)) == 1
    assert '<img src="/media/a.png" alt="a">' in html("![a](/media/a.png)")


@pytest.mark.parametrize(
    "tag", ["#نحو", "#جفت_کمینه", "#نیم\u200cفاصله", "#a/b", "#syntax-1", "#2026a", "#مَن"]
)
def test_tags_are_labels_without_a_link(tag):
    label = f'<span class="tag" dir="auto">{tag}</span>'
    assert html(f"{tag}، ({tag})") == f"<p>{label}، ({label})</p>"


@pytest.mark.parametrize(
    "text",
    ["#123", "#۱۲۳", "#fff", "#F0803C", "#f0803cff", "a#b", "# ", r"\#نحو", "#", "[#نحو](/a)"],
)
def test_these_are_not_tags(text):
    assert 'class="tag"' not in html(text)
    assert 'class="tag"' not in html(f"## {text}")


@pytest.mark.parametrize(
    "text", ["/tʰ/", "[ˈsɪntæks]", "/t͡ʃ/", "[ç]", "[bõ]", "/ðə kæt/", "[θ]", "/ɡol/"]
)
def test_phonetic_text(text):
    assert html(f"واج {text}، ({text})") == f"<p>واج {IPA.format(text)}، ({IPA.format(text)})</p>"


@pytest.mark.parametrize(
    "text",
    [
        "[café]",
        "[cafe\u0301]",
        "[مثل ʰ]",
        "km/h ʰ/x",
        "a / ʰ / b",
        "`/tʰ/`",
        "```\n/tʰ/\n```",
        "$/tʰ/$",
        "[/tʰ/](/a)",
        "https://a.org/ʃ/b/",
        "<code>/tʰ/</code>",
        '<a href="/a">/tʰ/</a>',
    ],
)
def test_these_are_not_phonetic_text(text):
    assert 'class="ipa"' not in html(text)


def test_math_keeps_the_source_for_the_browser():
    result = render("$x<1$ و $$y$$\n\n$$\n\\frac{1}{2}\n$$")
    assert '<span class="math-inline" dir="ltr">x&lt;1</span>' in result.html
    assert '<span class="math-block" dir="ltr">y</span>' in result.html
    assert '<div class="math-block" dir="ltr">\\frac{1}{2}</div>' in result.html
    assert result.has_math
    for text in ["$5 and $6", r"\$x\$", "`$x$`", "متن"]:
        assert not render(text).has_math


def test_mermaid_keeps_the_source_for_the_browser():
    result = render("> ```mermaid\n> graph TD; A-->B %% c\n> ```")
    assert '<pre class="mermaid" dir="ltr">graph TD; A--&gt;B %% c\n</pre>' in result.html
    assert result.has_mermaid
    assert not render("```\nmermaid\n```").has_mermaid


def test_heading_ids_and_table_of_contents():
    result = render(
        "# الف\n## می\u200cشود **و** `x`[^1]\n### الف\n#### د\n## الف\n## ؟!\n\n[^1]: a"
    )
    assert result.toc == [
        {"id": "الف", "title": "الف", "level": 2},
        {"id": "می-شود-و-x", "title": "می\u200cشود و x", "level": 2},
        {"id": "الف-2", "title": "الف", "level": 3},
        {"id": "الف-3", "title": "الف", "level": 2},
        {"id": "section", "title": "؟!", "level": 2},
    ]
    for item in result.toc:
        assert f'<h{item["level"]} id="{item["id"]}">' in result.html
    # The page title is the only first-level heading.
    assert "<h1" not in result.html and "<h4>د</h4>" in result.html


def test_numbered_id_never_repeats_a_written_one():
    ids = [item["id"] for item in render("## a 2\n## a\n## a").toc]
    assert ids == ["a-2", "a", "a-3"]


@pytest.mark.parametrize(
    ("text", "count"),
    [
        ("کتاب\u200cها را می\u200cخوانم", 3),
        ("**در**خت - دَر", 2),
        ("یک `کد اینجا` دو $x + y$ سه %%کامنت پنهان%%", 3),
        ("یک\n\n```\nکد\n```\n\n```mermaid\ngraph\n```\n\n$$\nx\n$$", 1),
        ("## یک دو\n- سه\n\n| چهار | پنج |\n|---|---|\n| شش | |", 6),
        ("یک[^1]\n\n[^1]: دو سه", 3),
        ("یک <b>دو</b> [سه](/address)", 3),
        ("<div>یک دو</div>", 2),
        # The title of the first callout is not written by anyone.
        ("> [!note]\n> یک\n\n> [!note] دو\n> سه", 3),
        ("یک\nدو", 2),
        ("[[نحو|یک دو]] #سه /tʰ/", 4),
    ],
)
def test_word_count(text, count):
    assert render(text).word_count == count


@pytest.mark.parametrize(
    ("words", "minutes"),
    [(1, 1), (WORDS_PER_MINUTE, 1), (WORDS_PER_MINUTE + 1, 2), (WORDS_PER_MINUTE * 8, 8)],
)
def test_reading_time(words, minutes):
    assert render("واج " * words).reading_time == minutes


@pytest.mark.parametrize(
    "text",
    [
        "<script>alert(1)</script>",
        "<img src=/a.png onerror=alert(1)>",
        "[a](javascript:alert(1))",
        '<a href="javascript:alert(1)">a</a>',
        '<a href="JaVaScRiPt:alert(1)">a</a>',
        '<iframe src="https://example.com"></iframe>',
        '<p style="position:fixed" onclick="alert(1)">a</p>',
        "<style>body{display:none}</style>",
        "<svg onload=alert(1)>",
        '<form action="https://example.com"><button>a</button></form>',
        "[[<script>alert(1)</script>]]",
        "[[نحو|<img src=x onerror=alert(1)>]]",
        "> [!note] <script>alert(1)</script>",
        "> [!<script>alert(1)</script>]",
        "$<script>alert(1)</script>$",
        "```mermaid\n<script>alert(1)</script>\n```",
        "#a<script>alert(1)</script>",
        "/ʃ<script>alert(1)</script>/",
        "![[plain.png|<script>alert(1)</script>]]",
    ],
)
def test_unsafe_html_never_reaches_the_page(text):
    result = html(text)
    for forbidden in ["<script", "<iframe", "<style", "<svg", "<form", "position"]:
        assert forbidden not in result
    # Inside a tag there is no script address and no event attribute.
    for tag in result.split("<")[1:]:
        attributes = tag.partition(">")[0].lower()
        assert "javascript:" not in attributes
        assert " on" not in attributes.replace(" onerror=alert(1)&gt;", "")


def test_unsafe_caption_is_escaped():
    class UnsafeFinder(NoReferences):
        def find_image(self, name):
            return ImageReference("/media/a.png", 1, 1, '"><script>', "<script>alert(1)</script>")

    result = render_markdown("![[a.png]]", "fa", UnsafeFinder()).html
    assert "<script" not in result
    assert "<figcaption>&lt;script&gt;alert(1)&lt;/script&gt;</figcaption>" in result


def test_engine_finds_nothing_without_a_finder():
    assert render_markdown("[[a]] ![[a.png]]", "en").html == "<p>a </p>\n"
