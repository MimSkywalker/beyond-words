import os
from urllib.parse import unquote, urlsplit

import pytest
from django.conf import settings
from django.contrib.auth import get_user_model
from playwright.sync_api import expect

# Playwright keeps an event loop running in the test thread, and Django then
# refuses normal database calls. The tests are not async, so this is safe here.
os.environ.setdefault("DJANGO_ALLOW_ASYNC_UNSAFE", "true")

# The first diagram has to load Mermaid, which takes up to 8 seconds on a busy computer.
expect.set_options(timeout=20_000)


def is_cancelled(request):
    """The editor stops an old preview while you type, and a list stops an old click."""
    is_ours = request.url.endswith("/markdown-preview/") or "x-partial" in request.headers
    return request.failure == "net::ERR_ABORTED" and is_ours


@pytest.fixture
def watched_page(page, live_server):
    """A page that fails the test on a missing file, script error or outside request."""
    responses, failed, script_errors = [], [], []
    page.on("response", lambda response: responses.append(response))
    page.on(
        "requestfailed",
        lambda request: is_cancelled(request) or failed.append((request.failure, request.url)),
    )
    page.on("pageerror", lambda error: script_errors.append(str(error)))
    yield page
    site = urlsplit(live_server.url).netloc
    assert {urlsplit(response.url).netloc for response in responses} == {site}
    assert [response.url for response in responses if response.status >= 400] == []
    assert failed == []
    assert script_errors == []


@pytest.fixture
def fateme(db):
    return get_user_model().objects.create_superuser("fateme", password="test-password")  # noqa: S106


@pytest.fixture
def log_in(live_server, client, fateme):
    def run(page):
        client.force_login(fateme)
        name = settings.SESSION_COOKIE_NAME
        cookie = {"name": name, "value": client.cookies[name].value, "url": live_server.url}
        page.context.add_cookies([cookie])

    return run


@pytest.fixture
def admin_page(watched_page, log_in):
    """A page that is logged in, and fails on any outside request."""
    log_in(watched_page)
    return watched_page


@pytest.fixture(params=[1440, 390], ids=["desktop", "mobile"])
def width(request, page):
    page.set_viewport_size({"width": request.param, "height": 900})
    return request.param


@pytest.fixture
def uploaded_files(page, settings):
    """Serve the uploaded files, which the test server does only when DEBUG is on."""

    def answer(route):
        name = unquote(route.request.url.rpartition("/media/")[2])
        route.fulfill(path=settings.MEDIA_ROOT / name)

    page.route("**/media/**", answer)


# Colors whose strongest part is green, by a margin that leaves the palette alone.
FIND_GREEN = """() => {
    const names = ["color", "backgroundColor", "borderTopColor", "outlineColor", "fill", "stroke"];
    const canvas = document.createElement("canvas").getContext("2d", {willReadFrequently: true});
    const isGreen = (value) => {
        canvas.clearRect(0, 0, 1, 1);
        canvas.fillStyle = "#000";
        canvas.fillStyle = value;
        canvas.fillRect(0, 0, 1, 1);
        const [red, green, blue, alpha] = canvas.getImageData(0, 0, 1, 1).data;
        return alpha > 0 && green > red + 12 && green > blue + 12;
    };
    return [...document.querySelectorAll("body, body *")].flatMap((element) => {
        const style = getComputedStyle(element);
        return names
            .filter((name) => style[name] && style[name] !== "none" && isGreen(style[name]))
            .map((name) => `${element.outerHTML.slice(0, 80)} ${name}: ${style[name]}`);
    });
}"""


@pytest.fixture
def assert_no_green():
    def check(page):
        # The check itself works.
        assert page.evaluate(
            f"""() => {{
                const probe = document.createElement("p");
                probe.style.color = "oklch(62.7% .194 149.214)";
                document.body.append(probe);
                const found = ({FIND_GREEN})().length;
                probe.remove();
                return found;
            }}"""
        )
        assert page.evaluate(FIND_GREEN) == []

    return check
