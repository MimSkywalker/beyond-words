import re
import threading
from urllib.parse import urlsplit
from wsgiref.simple_server import WSGIRequestHandler, make_server

import pytest
from django.core.management import call_command
from django.core.wsgi import get_wsgi_application
from playwright.sync_api import expect

from core.models import SiteSettings
from tests.testapp.factories import ArticleFactory

pytestmark = [pytest.mark.e2e, pytest.mark.urls("tests.testapp.root_urls")]

FLOWCHART = """```mermaid
flowchart TD
    A[واج کوچک‌ترین واحد معناساز زبان است] --> B{آیا معنای واژه عوض می‌شود؟}
    B -->|بله، جفت کمینه است| C([دو واج جداگانه داریم])
    B -->|خیر| D[واج‌گونه‌های یک واج هستند]
    D --> E["Allophone /tʰɲə/"]
```"""

OTHER_DIAGRAMS = """```mermaid
sequenceDiagram
    participant A as گوینده
    participant B as شنونده
    A->>B: پیام
    Note right of B: معنا
    B-->>A: پاسخ
```

```mermaid
pie title زبان‌ها
    "فارسی" : 40
    "کردی" : 30
    "ترکی" : 20
    "عربی" : 10
```

```mermaid
mindmap
  root((زبان))
    نحو
      گروه
    صرف
      تکواژ
    آواشناسی
```"""


@pytest.fixture(autouse=True)
def journal_is_on(db):
    SiteSettings(show_journal=True).save()


def open_text(page, address, text, language="fa"):
    """Publish a text and open its page. Return the names of the files it downloaded."""
    article = ArticleFactory(translated=True, **{"body_md_fa": "متن", f"body_md_{language}": text})
    files = []
    page.on("response", lambda response: files.append(urlsplit(response.url).path))
    page.goto(f"{address}/{language}/articles/{article.slug}/", wait_until="networkidle")
    return files


def wait_for_diagrams(page):
    page.wait_for_function("document.documentElement.dataset.diagrams === 'ready'")


# For every label: its text, its font, and how far it comes out of its box on each side.
LABELS = """() => [...document.querySelectorAll(".mermaid-diagram .node")].map((node) => {
    const label = node.querySelector("foreignObject span, foreignObject p, text");
    const range = document.createRange();
    range.selectNodeContents(label);
    const text = range.getBoundingClientRect();
    const shape = node.querySelector("rect, polygon, path").getBoundingClientRect();
    return {
        text: label.textContent.trim(),
        font: getComputedStyle(label).fontFamily,
        outside: Math.max(
            shape.left - text.left, text.right - shape.right,
            shape.top - text.top, text.bottom - shape.bottom,
        ),
    };
})"""


def check_flowchart(page):
    wait_for_diagrams(page)
    labels = page.evaluate(LABELS)
    assert [label["text"] for label in labels] == [
        "واج کوچک‌ترین واحد معناساز زبان است",
        "آیا معنای واژه عوض می‌شود؟",
        "دو واج جداگانه داریم",
        "واج‌گونه‌های یک واج هستند",
        "Allophone /tʰɲə/",
    ]
    for label in labels:
        assert label["font"].startswith('Shabnam, "EB Garamond"')
        assert label["outside"] <= 0, label
    assert page.evaluate("document.fonts.check('16px Shabnam', 'واج')")
    # Nothing is cut off: a label is never wider than the place Mermaid gave it.
    assert page.evaluate(
        """[...document.querySelectorAll(".mermaid-diagram foreignObject")].every(
            (box) => box.firstElementChild.scrollWidth <= Math.ceil(box.width.baseVal.value) + 1
        )"""
    )
    # The page itself fits the screen.
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")


def test_flowchart_with_persian_labels_fits_its_boxes(
    watched_page, live_server, width, assert_no_green
):
    open_text(watched_page, live_server.url, FLOWCHART)
    check_flowchart(watched_page)
    expect(watched_page.locator("pre.mermaid, .mermaid-workbench")).to_have_count(0)
    assert_no_green(watched_page)


def test_ipa_in_a_diagram_uses_eb_garamond(watched_page, live_server):
    open_text(watched_page, live_server.url, FLOWCHART)
    wait_for_diagrams(watched_page)
    # Ask the browser which fonts really drew each label.
    browser = watched_page.context.new_cdp_session(watched_page)
    browser.send("DOM.enable")
    browser.send("CSS.enable")
    root = browser.send("DOM.getDocument")["root"]["nodeId"]
    labels = browser.send(
        "DOM.querySelectorAll", {"nodeId": root, "selector": ".mermaid-diagram .node .nodeLabel"}
    )["nodeIds"]
    fonts = [
        {
            font["familyName"]
            for font in browser.send("CSS.getPlatformFontsForNode", {"nodeId": label})["fonts"]
        }
        for label in labels
    ]
    assert fonts[0] == {"Shabnam"}
    assert fonts[-1] == {"Shabnam", "EB Garamond"}


def test_other_diagrams_use_no_green(watched_page, live_server, assert_no_green):
    open_text(watched_page, live_server.url, OTHER_DIAGRAMS)
    wait_for_diagrams(watched_page)
    expect(watched_page.locator(".mermaid-diagram svg")).to_have_count(3)
    assert_no_green(watched_page)


def test_diagram_in_a_closed_callout_is_ready_when_it_opens(watched_page, live_server):
    text = "> [!note]- پاسخ\n" + "\n".join(f"> {line}" for line in FLOWCHART.splitlines())
    open_text(watched_page, live_server.url, text)
    wait_for_diagrams(watched_page)
    expect(watched_page.locator(".mermaid-diagram")).to_be_hidden()
    watched_page.get_by_text("پاسخ").click()
    expect(watched_page.locator(".mermaid-diagram")).to_be_visible()
    check_flowchart(watched_page)


def test_wrong_diagram_shows_its_source_and_does_not_stop_the_next_one(watched_page, live_server):
    open_text(
        watched_page, live_server.url, f"```mermaid\nflowchart TD\n  A[[[ --> \n```\n\n{FLOWCHART}"
    )
    check_flowchart(watched_page)
    expect(watched_page.locator("pre.mermaid")).to_have_text(re.compile("flowchart TD"))
    expect(watched_page.locator(".mermaid-diagram svg")).to_have_count(1)


def test_diagram_cannot_run_scripts_or_change_the_security_level(watched_page, live_server):
    text = """```mermaid
%%{init: {"securityLevel": "loose", "flowchart": {"htmlLabels": true}}}%%
flowchart TD
    A["<img src='data:image/png,x' onerror='window.hacked = 1'>متن"] --> B
    click A "javascript:window.hacked = 1"
    click B call alert("hacked")
```"""
    open_text(watched_page, live_server.url, text)
    wait_for_diagrams(watched_page)
    expect(watched_page.locator(".mermaid-diagram svg")).to_have_count(1)
    assert "javascript:" not in watched_page.locator(".mermaid-diagram").inner_html()
    watched_page.locator(".node").first.click()
    assert watched_page.evaluate("window.hacked") is None


@pytest.mark.parametrize(
    "node",
    [
        """B["<img src='https://outside.example/a.png'>متن"]""",
        """B@{ img: "https://outside.example/a.png", label: "عکس", w: 60, h: 60 }""",
    ],
    ids=["label", "image"],
)
def test_diagram_cannot_load_a_picture_from_another_site(page, live_server, node):
    # The browser asks this handler only for requests that would really leave the computer.
    sent, blocked = [], []

    def answer(route):
        sent.append(route.request.url)
        route.fulfill(status=200, body="")

    page.route("https://outside.example/**", answer)
    page.on("requestfailed", lambda request: blocked.append(request.failure))
    open_text(page, live_server.url, f"```mermaid\nflowchart TD\n    {node}\n    A --> B\n```")
    wait_for_diagrams(page)
    page.wait_for_load_state("networkidle")
    assert sent == []
    # The diagram did ask for the picture, so the rule of the page is what stopped it.
    assert "csp" in blocked


def test_formulas_are_drawn_and_a_wrong_one_shows_its_source(watched_page, live_server, width):
    text = r"""فرمول $x^2$ و $$y$$

$$
H(X) = -\sum_{x \in X} p(x) \log_2 p(x)
$$

$\frac{1$ $\href{javascript:alert(1)}{a}$"""
    open_text(watched_page, live_server.url, text)
    expect(watched_page.locator(".math-inline .katex")).to_have_count(2)
    expect(watched_page.locator(".math-block .katex-display")).to_have_count(2)
    error = watched_page.locator(".katex-error")
    expect(error).to_have_text(r"\frac{1")
    expect(error).to_have_css("color", "rgb(240, 128, 60)")
    assert "javascript:" not in str(
        watched_page.evaluate("[...document.links].map((link) => link.href)")
    )
    assert watched_page.evaluate("document.fonts.check('16px KaTeX_Main')")
    assert watched_page.evaluate("document.documentElement.scrollWidth <= innerWidth")


@pytest.mark.parametrize(
    ("text", "katex", "mermaid"),
    [("متن", False, False), ("$x$", True, False), ("```mermaid\npie\n```", False, True)],
    ids=["plain", "math", "diagram"],
)
def test_page_downloads_only_what_it_needs(watched_page, live_server, text, katex, mermaid):
    files = open_text(watched_page, live_server.url, text)
    assert any("/vendor/katex/" in file for file in files) is katex
    assert any("/vendor/mermaid/" in file for file in files) is mermaid
    # The big optional layout engine is only for diagrams that ask for it.
    assert not any("elk" in file for file in files)


@pytest.fixture
def production_static_site(settings, tmp_path):
    """The site behind WhiteNoise, with the static files that `collectstatic` really makes."""
    settings.ALLOWED_HOSTS = ["127.0.0.1"]
    settings.STATIC_ROOT = tmp_path / "static"
    settings.WHITENOISE_USE_FINDERS = False
    settings.WHITENOISE_AUTOREFRESH = False
    settings.STORAGES = {
        **settings.STORAGES,
        "staticfiles": {"BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"},
    }
    call_command("collectstatic", interactive=False, verbosity=0)

    class QuietHandler(WSGIRequestHandler):
        def log_message(self, *args):
            pass

    server = make_server("127.0.0.1", 0, get_wsgi_application(), handler_class=QuietHandler)
    thread = threading.Thread(target=server.serve_forever)
    thread.start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    thread.join()
    server.server_close()


@pytest.mark.django_db(transaction=True)
def test_split_mermaid_files_load_with_the_production_static_files(page, production_static_site):
    responses = []
    page.on("response", responses.append)
    open_text(page, production_static_site, f"$x$\n\n{FLOWCHART}")
    check_flowchart(page)
    expect(page.locator(".math-inline .katex")).to_have_count(1)

    assert [response.url for response in responses if response.status != 200] == []
    modules = [response for response in responses if response.url.endswith(".mjs")]
    assert len(modules) > 10
    for response in modules:
        content_type = response.headers["content-type"].partition(";")[0]
        assert content_type in ("text/javascript", "application/javascript")
    # The page used the files with a hash in their names, so this is the production storage.
    assert any(re.search(r"/js/content-mermaid\.\w{12}\.js$", each.url) for each in responses)
