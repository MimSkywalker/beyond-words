import math
import re
from dataclasses import dataclass, field

from django.utils import translation
from django.utils.translation import gettext
from markdown_it import MarkdownIt
from markdown_it.common.utils import escapeHtml
from mdit_py_plugins.dollarmath import dollarmath_plugin
from mdit_py_plugins.footnote import footnote_plugin
from mdit_py_plugins.front_matter import front_matter_plugin
from mdit_py_plugins.tasklists import tasklists_plugin

from core.formatting import format_digits

from .callouts import callouts_plugin
from .comments import comments_plugin
from .headings import headings_plugin
from .highlight import highlight_plugin
from .indentation import indentation_plugin
from .ipa import ipa_plugin
from .latin import latin_plugin
from .links import links_plugin
from .quotes import quotes_plugin
from .references import NoReferences
from .sanitize import sanitize
from .sound_rules import sound_rules_plugin
from .tags import tags_plugin

WORDS_PER_MINUTE = 200
MATH_TYPES = {"math_inline", "math_inline_double", "math_block"}


@dataclass
class RenderedText:
    html: str = ""
    toc: list = field(default_factory=list)
    # None means that there is no text at all.
    word_count: int | None = None
    reading_time: int | None = None
    has_math: bool = False
    has_mermaid: bool = False
    # Messages for Fateme, as lazy strings in the language of the admin.
    warnings: list = field(default_factory=list)


def render_markdown(text, language, references=None):
    """Turn Markdown into safe HTML for a page in the given language."""
    if not (text or "").strip():
        return RenderedText()
    env = {
        "finder": references or NoReferences(),
        "language": language,
        "warnings": [],
        "toc": [],
    }
    # Callout titles and footnote numbers are written in the language of the page.
    with translation.override(language):
        tokens = MARKDOWN.parse(text, env)
        html = MARKDOWN.renderer.render(tokens, MARKDOWN.options, env)
    html = sanitize(html, env["warnings"])
    types = {token.type for block in tokens for token in [block, *(block.children or [])]}
    words = count_words(tokens)
    return RenderedText(
        html=html,
        toc=env["toc"],
        word_count=words,
        reading_time=max(1, math.ceil(words / WORDS_PER_MINUTE)),
        has_math=bool(types & MATH_TYPES),
        has_mermaid=any(is_mermaid(token) for token in tokens),
        # The same missing image can be used twice, but one message is enough.
        warnings=list({str(warning): warning for warning in env["warnings"]}.values()),
    )


def count_words(tokens):
    """Count the words that a visitor reads, without code and formulas.

    Words are split only at spaces, so a half-space keeps a Persian word in one piece.
    """
    pieces = []
    for block in tokens:
        if block.type == "html_block":
            pieces.append(re.sub(r"<[^>]*>", " ", block.content))
        if block.type != "inline" or not block.meta.get("is_written", True):
            continue
        for token in block.children:
            if token.type in ("text", "tag", "ipa", "latin"):
                pieces.append(token.content)
            elif token.type in ("softbreak", "hardbreak", "html_inline", "code_inline"):
                pieces.append(" ")
        pieces.append(" ")
    return sum(any(map(str.isalnum, word)) for word in "".join(pieces).split())


def is_mermaid(token):
    return token.type == "fence" and token.info.strip().lower().partition(" ")[0] == "mermaid"


def render_code_block(self, tokens, index, options, env):
    content = escapeHtml(tokens[index].content)
    if is_mermaid(tokens[index]):
        # The browser draws the diagram from this text.
        return f'<pre class="mermaid" dir="ltr">{content}</pre>\n'
    return f'<pre dir="ltr"><code>{content}</code></pre>\n'


def render_inline_code(self, tokens, index, options, env):
    return f'<code dir="ltr">{escapeHtml(tokens[index].content)}</code>'


def render_math(self, tokens, index, options, env):
    """Keep the LaTeX source. The browser draws the formula with KaTeX."""
    token = tokens[index]
    content = escapeHtml(token.content.strip())
    if token.type == "math_block":
        return f'<div class="math-block" dir="ltr">{content}</div>\n'
    kind = "math-inline" if token.type == "math_inline" else "math-block"
    return f'<span class="{kind}" dir="ltr">{content}</span>'


def render_footnote_number(self, tokens, index, options, env):
    return format_digits(tokens[index].meta["id"] + 1)


def render_footnote_back_link(self, tokens, index, options, env):
    token = tokens[index]
    target = self.rules["footnote_anchor_name"](tokens, index, options, env)
    if token.meta["subId"] > 0:
        target += f":{token.meta['subId']}"
    label = escapeHtml(gettext("Back to the text"))
    return (
        f' <a href="#fnref{target}" class="footnote-backref" aria-label="{label}">\u21a9\ufe0e</a>'
    )


def build_parser():
    # "breaks" shows a single line break, as Obsidian does by default.
    md = MarkdownIt("default", {"html": True, "breaks": True, "linkify": True})
    # Only addresses with http:// or https:// become links by themselves.
    md.linkify.set({"fuzzy_link": False, "fuzzy_email": False})
    for schema in ("//", "ftp:"):
        md.linkify.add(schema, None)

    md.use(front_matter_plugin)
    md.use(footnote_plugin)
    md.use(tasklists_plugin)
    md.use(
        dollarmath_plugin,
        allow_labels=False,
        allow_space=False,
        allow_digits=False,
        double_inline=True,
    )
    for plugin in [
        indentation_plugin,
        comments_plugin,
        callouts_plugin,
        quotes_plugin,
        highlight_plugin,
        tags_plugin,
        links_plugin,
        sound_rules_plugin,
        ipa_plugin,
        latin_plugin,
        headings_plugin,
    ]:
        md.use(plugin)

    md.add_render_rule("fence", render_code_block)
    md.add_render_rule("code_inline", render_inline_code)
    for name in MATH_TYPES:
        md.add_render_rule(name, render_math)
    # A wide table scrolls inside this box, and not the whole page.
    md.add_render_rule("table_open", lambda *args: '<div class="table-box"><table>\n')
    md.add_render_rule("table_close", lambda *args: "</table></div>\n")
    md.add_render_rule("footnote_caption", render_footnote_number)
    md.add_render_rule("footnote_anchor", render_footnote_back_link)
    return md


MARKDOWN = build_parser()
