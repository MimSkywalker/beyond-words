"""Plain links that share a page. No script of another site is ever loaded."""

from dataclasses import dataclass
from urllib.parse import quote

from django.utils.translation import gettext as _


@dataclass(frozen=True)
class ShareLink:
    key: str
    label: str
    url: str


def share_links(url, title):
    """Return the links in the order of the design. `url` is the full address of the page."""
    address, text = quote(url, safe=""), quote(title, safe="")
    both = quote(f"{title}\n{url}", safe="")
    return [
        ShareLink("telegram", _("Telegram"), f"https://t.me/share/url?url={address}&text={text}"),
        ShareLink("whatsapp", _("WhatsApp"), f"https://wa.me/?text={both}"),
        ShareLink("x", _("X"), f"https://x.com/intent/post?url={address}&text={text}"),
        ShareLink(
            "linkedin",
            _("LinkedIn"),
            f"https://www.linkedin.com/sharing/share-offsite/?url={address}",
        ),
        ShareLink("email", _("Email"), f"mailto:?subject={text}&body={both}"),
    ]
