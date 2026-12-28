from django.core.exceptions import ValidationError
from django.utils.translation import gettext as _

from .formatting import format_digits

MAX_PDF_MEGABYTES = 5
MAX_ATTACHMENT_MEGABYTES = 20
PDF_START = b"%PDF-"
PDF_END = b"%%EOF"
# Some programs write a few more bytes after the end mark.
PDF_END_AREA = 1024


def validate_attachment(file):
    """Accept a larger PDF file, because a handout can have many pictures."""
    validate_pdf(file, limit=MAX_ATTACHMENT_MEGABYTES)


def validate_pdf(file, limit=MAX_PDF_MEGABYTES):
    """Accept only a complete PDF file of a reasonable size.

    This finds a renamed or cut-off file. It does not prove that every page can be opened.
    """
    # A file that is already saved was checked when it was uploaded, and may be gone since then.
    if getattr(file, "_committed", False):
        return
    if file.size > limit * 1024 * 1024:
        raise ValidationError(
            _("The file is too large. The limit is %(limit)s megabytes."),
            code="too_large",
            params={"limit": format_digits(limit)},
        )

    file.seek(0)
    start = file.read(len(PDF_START))
    file.seek(max(0, file.size - PDF_END_AREA))
    end = file.read()
    file.seek(0)
    if not file.name.lower().endswith(".pdf") or start != PDF_START:
        raise ValidationError(_("This is not a PDF file."), code="not_pdf")
    if PDF_END not in end:
        raise ValidationError(
            _("This PDF file is not complete. Save it again and upload the new file."),
            code="incomplete",
        )
