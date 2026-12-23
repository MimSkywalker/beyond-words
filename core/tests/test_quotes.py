"""The source of a quote, and the box around a table."""

import pytest

from core.markdown import render_markdown

pytestmark = pytest.mark.parametrize("language", ["fa", "en"])


def html(text, language):
    return render_markdown(text, language).html.replace("\n", "")


def source(text):
    return f'<p class="quote-source">{text}</p>'


@pytest.mark.parametrize("dash", ["—", "–", "--"])
@pytest.mark.parametrize("space", ["", " "])
@pytest.mark.parametrize("gap", ["\n> ", "  \n> ", "\\\n> ", "\n>\n> "])
def test_last_line_with_a_dash_is_the_source(language, dash, space, gap):
    result = html(f"> جمله{gap}{dash}{space}سوسور، *دوره*", language)
    assert result == (f"<blockquote><p>جمله</p>{source('سوسور، <em>دوره</em>')}</blockquote>")


def test_only_the_last_line_becomes_the_source(language):
    result = html("> one\n> two\n>\n> three\n> four\n> — five\n\nsix", language)
    assert f"four</p>{source('five')}</blockquote><p>six</p>" in result
    assert result.count("quote-source") == 1


@pytest.mark.parametrize(
    "text",
    [
        "> — تنها یک خط",
        "> جمله\n> بدون خط تیره",
        "> جمله\n> - مورد",
        "> جمله\n> -منفی",
        "> جمله\n> —",
        "> جمله\n> ---",
        "> — منبع\n> جمله",
        # A dialogue
        "> — سلام\n> — سلام، خوبی؟",
        "> او گفت:\n> — سلام\n>\n> — خداحافظ",
        # Not at the end of the quote itself
        "> جمله\n>\n> - مورد\n>   — منبع",
        "> جمله\n>\n> ```\n> a\n> — b\n> ```",
        # Not a quote
        "جمله\n— منبع",
        "- جمله\n  — منبع",
    ],
)
def test_these_have_no_source(language, text):
    assert "quote-source" not in html(text, language)


def test_quote_in_a_quote_has_its_own_source(language):
    result = html("> a\n> > b\n> > — c\n>\n> — d", language)
    assert result == (
        f"<blockquote><p>a</p><blockquote><p>b</p>{source('c')}</blockquote>"
        f"{source('d')}</blockquote>"
    )


@pytest.mark.parametrize("name", ["quote", "cite", "QUOTE"])
@pytest.mark.parametrize("fold", ["", "-", "+"])
@pytest.mark.parametrize("title", ["", " عنوان"])
@pytest.mark.parametrize("gap", ["\n> ", "\n>\n> "])
def test_source_in_a_quote_callout(language, name, fold, title, gap):
    result = html(f"> [!{name}]{fold}{title}\n> جمله{gap}— سوسور", language)
    assert f'<div class="callout-body"><p>جمله</p>{source("سوسور")}</div>' in result


@pytest.mark.parametrize("name", ["note", "tip", "warning", "example", "abstract"])
def test_other_callouts_have_no_source(language, name):
    assert "quote-source" not in html(f"> [!{name}]\n> جمله\n> — سوسور", language)


def test_callout_with_one_line_or_a_dialogue_has_no_source(language):
    assert "quote-source" not in html("> [!quote]\n> — سوسور", language)
    assert "quote-source" not in html("> [!quote]\n> — یک\n> — دو", language)
    assert "quote-source" not in html("> [!quote] — سوسور", language)


def test_quote_in_a_callout_and_a_callout_in_a_quote_callout(language):
    inside = html("> [!note]\n> a\n> > b\n> > — c", language)
    assert f"<blockquote><p>b</p>{source('c')}</blockquote>" in inside
    outside = html("> [!quote]\n> a\n>\n> > [!note]\n> > b\n> > — c", language)
    assert "quote-source" not in outside


def test_table_has_a_box_that_scrolls(language):
    result = html("| a | b |\n|---|---|\n| c | d |", language)
    assert result.startswith('<div class="table-box"><table><thead>')
    assert result.endswith("</tbody></table></div>")


def test_other_classes_are_still_removed(language):
    result = html('<p class="quote-source admin">a</p>\n\n<div class="admin">b</div>', language)
    assert "admin" not in result
