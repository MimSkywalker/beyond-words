"""The look of a text: nothing is wider than the screen, and code keeps Persian joined."""

import pytest
from playwright.sync_api import expect

from core.models import SiteSettings
from tests.testapp.factories import ArticleFactory

from .test_content import open_text, wait_for_diagrams
from .test_editor import open_editor, preview, write

pytestmark = [pytest.mark.e2e, pytest.mark.urls("tests.testapp.root_urls")]

SUM = "+".join(f"a_{{{number}}}" for number in range(40))
COLUMNS = 14
WIDE = f"""
| {" | ".join(["ستون"] * COLUMNS)} |
|{"---|" * COLUMNS}
| {" | ".join(["مقدار"] * COLUMNS)} |

```
{"واج = phoneme; " * 20}
```

$$
{SUM}
$$

فرمول $\\underbrace{{{SUM}}}_{{n}}$ در خط و $x^2$ کوتاه.

{"نشانیِ‌بدون‌فاصله" * 20} `{"code" * 60}`

```mermaid
flowchart LR
{chr(10).join(f"    A{number}[واج {number}] --> A{number + 1}[واج]" for number in range(12))}
```

> [!note] کادر
> | {" | ".join(["ستون"] * COLUMNS)} |
> |{"---|" * COLUMNS}
> | {" | ".join(["مقدار"] * COLUMNS)} |

- مورد
  ```
  {"code " * 60}
  ```
"""


@pytest.fixture(autouse=True)
def journal_is_on(db):
    SiteSettings(show_journal=True).save()


@pytest.mark.parametrize("language", ["fa", "en"])
def test_wide_parts_scroll_in_their_own_box(watched_page, live_server, language):
    page = watched_page
    open_text(page, live_server.url, WIDE, language)
    wait_for_diagrams(page)
    for width in [320, 390, 768, 1024, 1440]:
        page.set_viewport_size({"width": width, "height": 900})
        expect(page.locator(".math-wide")).to_have_count(1)
        assert page.evaluate("document.documentElement.scrollWidth") == width
        boxes = page.evaluate(
            """() => [...document.querySelectorAll(
                ".table-box, pre, .math-block, .math-wide, .mermaid-diagram"
            )].map((box) => {
                const start = box.scrollLeft;
                box.scrollLeft = 20;
                const right = box.scrollLeft;
                box.scrollLeft = -20;
                const moves = right !== box.scrollLeft;
                box.scrollLeft = start;
                const place = box.getBoundingClientRect();
                return [box.className || box.tagName, moves,
                    place.left >= 0 && place.right <= innerWidth];
            })"""
        )
        assert len(boxes) == 7
        assert all(moves and fits for _name, moves, fits in boxes), (width, boxes)


@pytest.mark.parametrize(("direction", "start"), [("RL", "right"), ("LR", "left")])
def test_wide_diagram_shows_its_first_box(watched_page, live_server, direction, start):
    page = watched_page
    page.set_viewport_size({"width": 320, "height": 900})
    chain = " --> ".join(f"A{number}[واج {number}]" for number in range(6))
    open_text(page, live_server.url, f"```mermaid\nflowchart {direction}\n{chain}\n```")
    wait_for_diagrams(page)
    distance = page.evaluate(
        """(side) => {
            const box = document.querySelector(".mermaid-diagram").getBoundingClientRect();
            const node = document.querySelector(".mermaid-diagram .node").getBoundingClientRect();
            return Math.abs(box[side] - node[side]);
        }""",
        start,
    )
    assert distance < 5


def used_fonts(page, selector):
    """Return the fonts that the browser really used for the letters of each element."""
    session = page.context.new_cdp_session(page)
    session.send("DOM.enable")
    session.send("CSS.enable")
    root = session.send("DOM.getDocument", {"depth": -1, "pierce": True})["root"]
    frame = find_frame(root)
    found = session.send(
        "DOM.querySelectorAll", {"nodeId": (frame or root)["nodeId"], "selector": selector}
    )
    return [
        {
            font["familyName"]
            for font in session.send("CSS.getPlatformFontsForNode", {"nodeId": node})["fonts"]
        }
        for node in found["nodeIds"]
    ]


def find_frame(node):
    """Return the document of the live preview, if there is one."""
    if "contentDocument" in node:
        return node["contentDocument"]
    return next(filter(None, map(find_frame, node.get("children", []))), None)


@pytest.mark.parametrize("text", ["`واج‌شناسی`", "```\nواج‌شناسی\n```"])
def test_persian_in_code_is_joined(watched_page, live_server, text):
    page = watched_page
    open_text(page, live_server.url, f"{text}\n\nمتن")
    assert used_fonts(page, ".prose code") == [{"Shabnam"}]
    # Joined letters are narrower than the same letters one by one.
    joined, apart = page.evaluate(
        """() => {
            const code = document.querySelector(".prose code");
            const measure = (text) => {
                const span = document.createElement("span");
                span.textContent = text;
                code.append(span);
                const { width } = span.getBoundingClientRect();
                span.remove();
                return width;
            };
            return [measure("شناسی"), [..."شناسی"].reduce((sum, one) => sum + measure(one), 0)];
        }"""
    )
    assert joined < apart * 0.9


def test_phonetic_text_uses_eb_garamond_and_is_never_italic(watched_page, live_server):
    page = watched_page
    open_text(page, live_server.url, "*واج /tʰ/*")
    ipa = page.locator(".prose .ipa")
    expect(ipa).to_have_css("font-style", "normal")
    assert ipa.evaluate("(e) => getComputedStyle(e).fontFamily").startswith('"EB Garamond"')


def test_folded_box_opens_with_the_keyboard(watched_page, live_server):
    page = watched_page
    open_text(page, live_server.url, "> [!example]- پاسخ\n> متن پنهان")
    title = page.locator("summary")
    title.focus()
    page.keyboard.press("Tab")
    page.keyboard.press("Shift+Tab")
    expect(title).to_be_focused()
    expect(title).to_have_css("outline", "2px solid rgb(68, 68, 65)")
    page.keyboard.press("Enter")
    expect(page.get_by_text("متن پنهان")).to_be_visible()


STYLES = """(root) => Object.fromEntries(
    ["h2", "p", "a", "blockquote", ".quote-source", "mark", "code", "li", "table", "th",
     ".callout", ".callout-title"].map((selector) => {
        const style = getComputedStyle(root.querySelector(`.prose ${selector}`));
        return [selector, ["fontFamily", "fontSize", "fontWeight", "lineHeight", "color",
            "backgroundColor", "paddingInlineStart", "borderInlineStartColor",
            "textDecorationColor", "marginBlockStart"].map((name) => style[name])];
    }),
)"""


@pytest.mark.parametrize("language", ["fa", "en"])
def test_live_preview_looks_like_the_site(admin_page, live_server, language):
    page = admin_page
    text = (
        "## عنوان\n\nمتن ==مهم== `کد` [پیوند](/fa/)\n\n> نقل\n> — نویسنده\n\n- یک\n\n"
        "| الف | ب |\n|---|---|\n| پ | ت |\n\n> [!quote] کادر\n> جمله\n> -- منبع"
    )
    article = ArticleFactory(show_in_english=True, body_md_fa="x", body_md_en="x")
    editor = open_editor(page, live_server, article, language)
    write(page, editor, "\n\n" + text)
    frame = preview(editor)
    expect(frame.locator(".quote-source")).to_have_text(["نویسنده", "منبع"])
    frame_width = frame.locator("html").evaluate("() => innerWidth")
    in_preview = frame.locator("html").evaluate(STYLES)

    # The same width, because the sizes are smaller on a small screen.
    page.set_viewport_size({"width": frame_width, "height": 900})
    page.goto("about:blank")
    open_text(page, live_server.url, "x\n\n" + text, language)
    assert page.locator("html").evaluate(STYLES) == in_preview


# The characters of an element from left to right, line by line, as they are on the screen.
VISUAL_ORDER = """(element) => {
    const walker = document.createTreeWalker(element, NodeFilter.SHOW_TEXT);
    const characters = [];
    while (walker.nextNode()) {
        const node = walker.currentNode;
        for (let index = 0; index < node.length; index++) {
            const range = document.createRange();
            range.setStart(node, index);
            range.setEnd(node, index + 1);
            const { left, width, top, height } = range.getBoundingClientRect();
            if (width === 0 || !node.data[index].trim()) continue;
            characters.push({ text: node.data[index], left, middle: top + height / 2 });
        }
    }
    const lines = [];
    for (const character of characters) {
        const line = lines.find(([first]) => Math.abs(first.middle - character.middle) < 12);
        line ? line.push(character) : lines.push([character]);
    }
    return lines.map((line) =>
        line.sort((a, b) => a.left - b.left).map(({ text }) => text).join("")
    );
}"""
SOUND_RULES = [
    ("/t/ → [tʰ] / #__", "/t/→[tʰ]/#__"),
    ("/b/ → [p] / __#", "/b/→[p]/__#"),
    ("/n/ → [m] / __ [b]", "/n/→[m]/__[b]"),
    ("/d/ → ∅ / V__V", "/d/→∅/V__V"),
]
ORDERS = [
    ("/t/ → [tʰ]", "/t/→[tʰ]"),
    ("/tɒːɾ/ , /dɒːɾ/", "/tɒːɾ/,/dɒːɾ/"),
    ("/t/ – /d/", "/t/–/d/"),
    ("[dast] ~ [das] ≠ /dast/", "[dast]~[das]≠/dast/"),
    ("**/t/** → *[tʰ]*", "/t/→[tʰ]"),
    # The Persian comma ends the sequence, so this list goes from right to left.
    ("/t/، /d/، /k/", "/k/،/d/،/t/"),
    ("/t/ → [tʰ]، /d/ → [d]", "/d/→[d]،/t/→[tʰ]"),
    ("/t/ → [tʰ]، cat، /d/ , /k/", "/d/,/k/،cat،/t/→[tʰ]"),
    *SOUND_RULES,
    # Between Persian words, whose letters go from right to left.
    *((f"واج {rule} است", f"{'است'[::-1]}{order}{'واج'[::-1]}") for rule, order in SOUND_RULES),
    # Fateme writes other rules as code, which has its own order.
    *(
        text
        for rule in ["C → V / __#", "[+voice] → [-voice] / __#", "#C__ → x_1 , (a), 12"]
        for text in [
            (f"`{rule}`", rule.replace(" ", "")),
            (f"واج `{rule}` است", f"{'است'[::-1]}{rule.replace(' ', '')}{'واج'[::-1]}"),
        ]
    ),
    (
        "/t/ → [tʰ] / #__، /b/ → [p] / __#؛",
        "؛/b/→[p]/__#،/t/→[tʰ]/#__",
    ),
]


def in_every_place(texts):
    """Every text in a paragraph, a table head and a table cell."""
    return "\n\n".join([*texts, *(f"| {text} |\n|---|\n| {text} |" for text in texts)])


IN_ORDER = in_every_place([text for text, _order in ORDERS])


def check_orders(page_or_frame, orders=ORDERS):
    for selector in [".prose > p", ".prose th", ".prose td"]:
        parts = page_or_frame.locator(selector)
        expect(parts).to_have_count(len(orders))
        shown = [part.evaluate(VISUAL_ORDER) for part in parts.all()]
        assert shown == [[order] for _text, order in orders]


def test_transcriptions_keep_their_order_on_a_persian_page(watched_page, live_server, width):
    open_text(watched_page, live_server.url, IN_ORDER)
    check_orders(watched_page)


def test_transcriptions_keep_their_order_in_the_live_preview(admin_page, live_server):
    editor = open_editor(admin_page, live_server, ArticleFactory(body_md_fa=""))
    write(admin_page, editor, IN_ORDER)
    check_orders(preview(editor))


def test_transcriptions_keep_their_order_between_persian_words(watched_page, live_server):
    page = watched_page
    text = "واج /t/ → [tʰ] است\nو /t/ →\n[tʰ]"
    for language in ["fa", "en"]:
        open_text(page, live_server.url, text, language)
        first, second, third = page.locator(".prose > p").evaluate(VISUAL_ORDER)
        assert "/t/→[tʰ]" in first
        assert "/t/→" in second
        assert third == "[tʰ]"


def in_persian(text, order=None):
    """Return a text and its order between two Persian words."""
    return f"هجای {text} است", f"{'است'[::-1]}{order or text}{'هجای'[::-1]}"


LATIN_ORDERS = [
    order
    for text in [
        *("(C)V(C)", "CV(CC)", "C1V", "[+voice]", "NP[+wh]", "*goed", "?goed", "+Past"),
        *("-ed", "un-", "C#", "Chomsky(1957)"),
    ]
    for order in [(text, text), in_persian(text)]
] + [
    # Brackets that belong to the Persian sentence. The browser mirrors them.
    in_persian("(syntax)", ")syntax("),
    in_persian("(*goed)", ")*goed("),
    in_persian("*the cat [NP sleep]", "*thecat[NPsleep]"),
    in_persian("**(C)V(C)**", "(C)V(C)"),
    in_persian("[(C)V(C)](/a)", "(C)V(C)"),
    in_persian("*ketābs", "*ketābs"),
    ("(C)V(C).", ".(C)V(C)"),
    ("CV، CVC، (C)V(C)", "(C)V(C)،CVC،CV"),
]
LATIN_WORDS = ["ketāb", "šir", "arkadaşıma", "Jiří", "café", "ʿarabī"]
PLAIN_TEXTS = ["واژهٔ cat است", "C1V", "(C)V(C)", "verdim"]


def check_fonts(page):
    for place in [".prose > p", ".prose th", ".prose td"]:
        words = used_fonts(page, f"{place} .latin")
        assert words == [{"EB Garamond"}] * len(LATIN_WORDS)
        texts = used_fonts(page, f"{place}:not(:has(.latin))")
        assert texts == [{"Shabnam"}] * len(PLAIN_TEXTS)


def test_latin_expressions_keep_their_order(watched_page, live_server, width):
    open_text(watched_page, live_server.url, in_every_place([text for text, _ in LATIN_ORDERS]))
    check_orders(watched_page, LATIN_ORDERS)


def test_latin_words_have_one_font(watched_page, live_server):
    texts = [f"واژهٔ {word} است" for word in LATIN_WORDS] + PLAIN_TEXTS
    open_text(watched_page, live_server.url, in_every_place(texts))
    check_fonts(watched_page)


def test_latin_text_in_the_live_preview(admin_page, live_server):
    editor = open_editor(admin_page, live_server, ArticleFactory(body_md_fa=""))
    write(admin_page, editor, in_every_place([text for text, _ in LATIN_ORDERS]))
    check_orders(preview(editor), LATIN_ORDERS)


def test_latin_fonts_in_the_live_preview(admin_page, live_server):
    editor = open_editor(admin_page, live_server, ArticleFactory(body_md_fa=""))
    texts = [f"واژهٔ {word} است" for word in LATIN_WORDS] + PLAIN_TEXTS
    write(admin_page, editor, in_every_place(texts))
    expect(preview(editor).locator(".latin")).to_have_count(3 * len(LATIN_WORDS))
    check_fonts(admin_page)


def test_latin_text_on_an_english_page_stays_as_it_was(watched_page, live_server):
    open_text(watched_page, live_server.url, "(C)V(C) *goed [+voice] ketāb", "en")
    expect(watched_page.locator(".prose .latin")).to_have_count(0)
    paragraph = watched_page.locator(".prose > p")
    assert paragraph.evaluate(VISUAL_ORDER) == ["(C)V(C)*goed[+voice]ketāb"]
    assert used_fonts(watched_page, ".prose > p") == [{"EB Garamond"}]
