"""Obsidian links and embeds: [[Title]], [[Title|text]], ![[photo.jpg|300]] and ![[Title]]."""

import re

from django.utils.text import format_lazy
from django.utils.translation import gettext_lazy as _

from .sound_rules import text_with_ipa_html

IMAGE_NAME = re.compile(r"\.(?:jpe?g|png|gif|webp|svg|avif|bmp|tiff?|heic)$", re.IGNORECASE)
SIZE = re.compile(r"(\d{1,4})(?:x(\d{1,4}))?")


def links_plugin(md):
    md.inline.ruler.before("link", "wikilink", find_link)
    md.inline.ruler.before("image", "embed", find_embed)
    md.core.ruler.push("figures", make_figures)
    md.add_render_rule("embed", render_embed)
    md.add_render_rule("figure", render_figure)


def match_brackets(source, start):
    """Return the content of [[...]] and the position after it, or None if it is not a link."""
    if not source.startswith("[[", start):
        return None
    first = None
    for end in range(start + 2, len(source) - 1):
        if source.startswith("[[", end) and first is None:
            # The first pair was never closed; the link starts later.
            return None
        if not source.startswith("]]", end):
            continue
        content = source[start + 2 : end]
        first = first or (content, end + 2)
        # A title can have brackets of its own: [[a [b]]].
        if content.count("[") == content.count("]"):
            return content, end + 2
        if not source.startswith("]", end + 2):
            break
    return first


def split_parts(content):
    """Return the target and the text after "|", with every group of spaces made one."""
    target, _separator, text = " ".join(content.split()).partition("|")
    # A table cell needs "\|". The table rule removes the "\", but outside a table it stays.
    return target.rstrip("\\ "), text.strip()


def find_link(state, silent):
    match = match_brackets(state.src, state.pos)
    if not match:
        return False
    content, end = match
    if not silent:
        push_link(state, *split_parts(content))
    state.pos = end
    return True


def find_embed(state, silent):
    if state.src[state.pos] != "!":
        return False
    match = match_brackets(state.src, state.pos + 1)
    if not match:
        return False
    content, end = match
    if not silent:
        target, text = split_parts(content)
        if IMAGE_NAME.search(target):
            push_image(state, target, text)
        else:
            push_link(state, target, text)
    state.pos = end
    return True


def push_link(state, target, text):
    title, _separator, heading = target.partition("#")
    title = title.strip()
    url = None
    if not state.linkLevel:
        # The whole target first: a real title can have "#" in it.
        for candidate in dict.fromkeys([target, title]):
            if candidate and not url:
                url = state.env["finder"].find_link(candidate, state.env["warnings"].append)
                title = candidate if url else title
    text = text or title or heading.lstrip("#^ ")
    if url:
        state.push("link_open", "a", 1).attrs = {"href": url}
    state.push("text", "", 0).content = text
    if url:
        state.push("link_close", "a", -1)


def push_image(state, target, options):
    # Obsidian can write the folder too, but the image library has no folders.
    name = target.rpartition("/")[2]
    image = state.env["finder"].find_image(name)
    if image is None:
        state.env["warnings"].append(
            format_lazy(_("The image “{name}” is not in the image library."), name=name)
        )
        return
    width, height, alt = image.width, image.height, image.alt
    for option in filter(None, (part.strip(" \\") for part in options.split("|"))):
        size = SIZE.fullmatch(option)
        if not size:
            alt = option
        elif size[2]:
            width, height = int(size[1]), int(size[2])
        else:
            if image.width and image.height:
                height = max(1, round(image.height * int(size[1]) / image.width))
            width = int(size[1])
    token = state.push("embed", "img", 0)
    token.attrs = {"src": image.url, "alt": alt, "loading": "lazy"}
    if width:
        token.attrs["width"] = width
    if height:
        token.attrs["height"] = height
    token.meta["caption"] = image.caption


def make_figures(state):
    """Turn a paragraph that holds only images into figures, and drop an empty paragraph."""
    tokens, result, index = state.tokens, [], 0
    while index < len(tokens):
        if tokens[index].type == "paragraph_open":
            content = [token for token in tokens[index + 1].children if not is_space(token)]
            if all(token.type == "embed" for token in content):
                for token in content:
                    token.type, token.block = "figure", True
                    result.append(token)
                index += 3
                continue
        result.append(tokens[index])
        index += 1
    state.tokens = result


def is_space(token):
    return token.type in ("softbreak", "hardbreak") or (
        token.type == "text" and not token.content.strip()
    )


def render_embed(self, tokens, index, options, env):
    return f"<img{self.renderAttrs(tokens[index])}>"


def render_figure(self, tokens, index, options, env):
    caption = tokens[index].meta["caption"]
    caption = (
        f"<figcaption>{text_with_ipa_html(caption, env['language'])}</figcaption>"
        if caption
        else ""
    )
    return f"<figure>{render_embed(self, tokens, index, options, env)}{caption}</figure>\n"
