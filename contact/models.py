from urllib.parse import quote

from django.conf import settings
from django.db import models
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from core.models import OrderedItem


def mailto(address):
    """Return a link for an address that a visitor wrote.

    A correct address can hold signs such as "?" and "&", and in a link those could add
    more people or a text to the answer.
    """
    return f"mailto:{quote(address, safe='@')}"


class Service(OrderedItem):  # noqa: DJ008 (`OrderedItem` defines `__str__`)
    class Icon(models.TextChoices):
        """Names of the files in `static/vendor/lucide/`. A new icon needs its file there."""

        USERS = "users", _("People")
        BOOK_OPEN = "book-open", _("Open book")
        CLIPBOARD_CHECK = "clipboard-check", _("Clipboard with a check mark")
        FILE_SEARCH = "file-search", _("Page with a magnifier")
        PEN_LINE = "pen-line", _("Pen")
        PRESENTATION = "presentation", _("Presentation board")
        HANDSHAKE = "handshake", _("Handshake")
        FEATHER = "feather", _("Feather")
        MESSAGE_SQUARE_QUOTE = "message-square-quote", _("Speech bubble with a quotation mark")
        GRADUATION_CAP = "graduation-cap", _("Graduation cap")
        LANGUAGES = "languages", _("Two alphabets")
        MIC = "mic", _("Microphone")
        GLOBE = "globe", _("Globe")
        LIGHTBULB = "lightbulb", _("Light bulb")

    required_texts = ("title",)
    optional_texts = ("description",)

    title = models.CharField(
        _("service title"),
        max_length=200,
        help_text=_("Also an option of the message subject in the contact form."),
    )
    description = models.CharField(
        _("short description"),
        max_length=300,
        blank=True,
        help_text=_("One short sentence under the title. You can leave it empty."),
    )
    icon = models.CharField(_("icon"), max_length=40, choices=Icon)

    class Meta(OrderedItem.Meta):
        verbose_name = _("service")
        verbose_name_plural = _("services")


class ContactMessage(models.Model):
    """A message from the contact form. Only the visitor writes it, so nobody can edit it."""

    name = models.CharField(_("sender name"), max_length=100)
    email = models.EmailField(_("sender email"))
    phone = models.CharField(_("sender phone"), max_length=30, blank=True)
    service = models.ForeignKey(
        Service,
        verbose_name=_("service"),
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="messages",
    )
    # The Persian title as it was then, so that it stays after the service changes or is deleted.
    subject = models.CharField(_("message subject"), max_length=200)
    body = models.TextField(_("message text"), max_length=5000)
    language = models.CharField(_("page language"), max_length=2, choices=settings.LANGUAGES)
    # Not `auto_now_add`, because the demo messages have fixed dates.
    created_at = models.DateTimeField(_("received at"), default=timezone.now, editable=False)
    is_read = models.BooleanField(
        _("status"), default=False, choices=[(False, _("Unread")), (True, _("Read"))]
    )
    # Only for the limit on the number of messages. The address itself is never stored.
    ip_hash = models.CharField(
        _("code made from the IP address"), max_length=64, blank=True, editable=False
    )

    class Meta:
        verbose_name = _("message")
        verbose_name_plural = _("messages")
        ordering = ["-created_at", "-pk"]
        indexes = [models.Index(fields=["ip_hash", "created_at"], name="contact_message_limit")]

    def __str__(self):
        return f"{self.name}: {self.subject}"
