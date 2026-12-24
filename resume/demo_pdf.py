"""The sample PDF files of the demo data, printed by the browser of the browser tests.

A browser joins the Persian letters correctly and keeps the text real: it stays sharp in
print, and can be selected. Playwright is a development tool, so the live site cannot do this.
"""

import re
from base64 import b64encode
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from django.conf import settings
from django.core.files.base import ContentFile
from django.template import engines
from django.utils import translation

# A comment behind the end of the PDF. No reader shows it, and no real file has it.
MARKER = b"%beyond-words-demo-file\n"
TEMPLATE = Path(__file__).parent / "demo_data/resume_pdf.html"
FONTS = {
    "shabnam": "shabnam/Shabnam-Regular.woff2",
    "shabnam_bold": "shabnam/Shabnam-Bold.woff2",
    "garamond": "eb-garamond/EBGaramond.woff2",
}


# A browser says nothing about a damaged font: it only uses another one.
BROKEN_FONTS = """document.fonts.ready.then(
    fonts => [...fonts].filter(font => font.status === "error").map(font => font.family)
)"""


class PdfPrinterFailed(Exception):
    """The browser is missing, cannot start, or stopped while it was printing."""


def is_demo_pdf(file):
    """Tell whether a file was made here, whatever its name is. A missing file was not."""
    try:
        with file.open("rb") as opened:
            opened.seek(max(0, opened.size - len(MARKER)))
            return opened.read() == MARKER
    except FileNotFoundError:
        return False


def make_pdfs(get_context):
    """Return {language: file}. `get_context` is called once in every language."""
    pages = {}
    template = engines["django"].from_string(TEMPLATE.read_text(encoding="utf-8"))
    fonts = {
        name: b64encode((settings.BASE_DIR / "static/fonts" / path).read_bytes()).decode()
        for name, path in FONTS.items()
    }
    for language, _name in settings.LANGUAGES:
        with translation.override(language):
            pages[language] = template.render(
                get_context() | {"language": language, "fonts": fonts}
            )
    # Playwright refuses to start in a thread that already runs a browser, as in the tests.
    with ThreadPoolExecutor(max_workers=1) as executor:
        pdfs = executor.submit(print_pages, pages).result()
    return {language: ContentFile(pdf + MARKER) for language, pdf in pdfs.items()}


def print_pages(pages):
    """Print with the browser. Only its own problems become PdfPrinterFailed, never our bugs."""
    try:
        from playwright.sync_api import Error, sync_playwright
    except ImportError as error:
        raise PdfPrinterFailed(f"Playwright is not installed ({error})") from error
    try:
        playwright = sync_playwright().start()
    # Playwright raises a plain Exception here, for example when its driver stops at once.
    except Exception as error:
        raise PdfPrinterFailed(one_line(error)) from error

    pdfs = {}
    try:
        browser = playwright.chromium.launch()
        page = browser.new_page()
        for language, html in pages.items():
            page.set_content(html)
            broken_fonts = page.evaluate(BROKEN_FONTS)
            if broken_fonts:
                raise ValueError(f"The browser cannot read these fonts: {broken_fonts}")
            pdfs[language] = page.pdf(prefer_css_page_size=True, print_background=True)
        browser.close()
    except Error as error:
        raise PdfPrinterFailed(one_line(error)) from error
    finally:
        playwright.stop()
    return pdfs


def one_line(error):
    """Return the message of an error without line breaks and without the frame around it."""
    return " ".join(re.sub("[\u2550-\u256c]", " ", str(error)).split())
