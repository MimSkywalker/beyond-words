import re

import pytest

from core.models import SiteSettings
from resume.demo import page_context
from resume.demo_pdf import FONTS, PdfPrinterFailed, is_demo_pdf, make_pdfs

pytestmark = [pytest.mark.e2e, pytest.mark.django_db]


def test_sample_pdfs_are_small_and_have_real_text(page):
    """The other browser of the tests is running here too, which must not be a problem."""
    SiteSettings(site_name_fa="نام نمونه", site_name_en="Sample Name").save()
    pdfs = make_pdfs(page_context)
    for language, font in [("fa", b"Shabnam"), ("en", b"EBGaramond")]:
        file = pdfs[language]
        assert is_demo_pdf(file)
        file.open()
        content = file.read()
        assert content.startswith(b"%PDF-")
        assert len(content) < 1024 * 1024
        # Two A4 pages, with fonts and a map from signs to letters, and no picture of a text.
        assert len(re.findall(rb"/Type /Page\b(?!s)", content)) == 2
        assert set(re.findall(rb"/MediaBox \[0 0 (\d+)[.\d]* (\d+)", content)) <= {
            (b"594", b"841"),
            (b"595", b"842"),
            (b"595", b"841"),
            (b"594", b"842"),
        }
        assert font in content
        assert b"/ToUnicode" in content
        assert b"/Subtype /Image" not in content


def test_missing_browser_is_reported(monkeypatch, tmp_path):
    monkeypatch.setenv("PLAYWRIGHT_BROWSERS_PATH", str(tmp_path))
    with pytest.raises(PdfPrinterFailed, match="Executable doesn't exist"):
        make_pdfs(page_context)


def test_damaged_font_is_an_error(monkeypatch, tmp_path):
    font = tmp_path / "damaged.woff2"
    font.write_bytes(b"not a font")
    monkeypatch.setitem(FONTS, "shabnam", str(font))
    with pytest.raises(ValueError, match="Shabnam"):
        make_pdfs(page_context)
