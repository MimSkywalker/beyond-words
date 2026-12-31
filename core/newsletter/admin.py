"""The subscribers and the newsletters in the panel. `core.admin` imports this at its end."""

from django import forms
from django.contrib import admin, messages
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from django.urls import reverse
from django.utils.html import format_html
from django.utils.translation import gettext_lazy as _
from django.utils.translation import ngettext
from unfold.admin import ModelAdmin
from unfold.decorators import action, display
from unfold.forms import BaseDialogForm

from core.formatting import format_datetime, format_digits
from core.languages import in_language
from core.models import Delivery, Newsletter, SiteSettings, Subscriber

from .emails import build_test
from .export import export_subscribers
from .sending import CannotSend, queue, recipients, try_again
from .text import render_body

REFUSED = {
    "not_draft": _("This newsletter was already sent, so nothing was sent now."),
    "nobody": _("Nothing was sent: this language has no confirmed subscriber."),
    "items": _("Nothing was sent. Readers cannot open these items:"),
}


@admin.register(Subscriber)
class SubscriberAdmin(ModelAdmin):
    """The addresses can be read and deleted. Only their owners can add them."""

    menu_icon = "contact_mail"
    fields = ["email_text", "language", "status", "signed_up", "confirmed", "unsubscribed"]
    readonly_fields = fields
    list_display = ["email_text", "language", "status_text", "signed_up"]
    list_filter = ["status", "language"]
    search_fields = ["email"]
    actions_list = ["export"]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def log_deletions(self, request, queryset):
        """Keep no history: it would hold the address of a person who is deleted."""

    @action(
        description=_("Download the list (CSV)"),
        icon="download",
        permissions=["view"],
        url_path="export",
    )
    def export(self, request):
        return export_subscribers(Subscriber.objects.order_by("-created_at", "-pk"))

    @admin.display(description=_("email"), ordering="email")
    def email_text(self, obj):
        return format_html('<span dir="ltr">{}</span>', obj.email)

    @display(
        description=_("status"),
        ordering="status",
        label={
            Subscriber.Status.WAITING: "warning",
            Subscriber.Status.CONFIRMED: "primary",
            Subscriber.Status.UNSUBSCRIBED: "info",
        },
    )
    def status_text(self, obj):
        return obj.status, obj.get_status_display()

    @admin.display(description=_("signed up at"), ordering="created_at")
    def signed_up(self, obj):
        return format_datetime(obj.created_at)

    @admin.display(description=_("confirmed at"))
    def confirmed(self, obj):
        return format_datetime(obj.confirmed_at) if obj.confirmed_at else None

    @admin.display(description=_("unsubscribed at"))
    def unsubscribed(self, obj):
        return format_datetime(obj.unsubscribed_at) if obj.unsubscribed_at else None


def test_address(request):
    """Return where a test goes: to the person in the panel, or where the messages go."""
    site_settings = SiteSettings.load()
    return request.user.email or site_settings.message_email or site_settings.email


class NewsletterDialog(BaseDialogForm):
    form_before_template = "newsletter/dialog.html"

    def get_before_template_context(self, request, object_id=None):
        newsletter = get_object_or_404(Newsletter, pk=object_id)
        return self.get_numbers(request, newsletter)


class SendDialog(NewsletterDialog):
    def get_numbers(self, request, newsletter):
        count = recipients(newsletter).count()
        return {"count": count, "language": newsletter.get_language_display()}


class TestDialog(NewsletterDialog):
    def get_numbers(self, request, newsletter):
        return {"address": test_address(request), "is_test": True}


class TryAgainDialog(NewsletterDialog):
    def get_numbers(self, request, newsletter):
        failed = newsletter.deliveries.filter(status=Delivery.Status.FAILED)
        return {"count": failed.count(), "is_again": True}


class NewsletterForm(forms.ModelForm):
    def clean(self):
        cleaned_data = super().clean()
        if cleaned_data.get("language") == "en":
            for name in ["lessons", "episodes"]:
                hidden = [
                    item.title_fa
                    for item in cleaned_data.get(name) or []
                    if not item.show_in_english
                ]
                if hidden:
                    error = _("These are not in the English section: %s") % _(", ").join(hidden)
                    self.add_error(name, error)
        return cleaned_data


@admin.register(Newsletter)
class NewsletterAdmin(ModelAdmin):
    menu_icon = "outgoing_mail"
    form = NewsletterForm
    autocomplete_fields = ["lessons", "episodes"]
    readonly_fields = ["status", "web_page", "progress", "started", "finished"]
    list_display = ["subject", "language", "status_text", "progress", "started"]
    list_filter = ["status", "language"]
    search_fields = ["subject"]
    actions_detail = ["send_test", "send_to_all", "send_failed_again"]

    # Which buttons a newsletter has. The work itself checks the status again.
    BUTTONS = {
        Newsletter.Status.DRAFT: ["send_test", "send_to_all"],
        Newsletter.Status.QUEUED: ["send_failed_again"],
        Newsletter.Status.SENT: ["send_failed_again"],
    }

    def get_fieldsets(self, request, obj=None):
        fields = ["language", "subject", "summary", "body_md", "lessons", "episodes"]
        if obj is None:
            return [(None, {"fields": fields})]
        details = ["status", "web_page"]
        if obj.status != Newsletter.Status.DRAFT:
            details += ["progress", "started", "finished"]
        return [(None, {"fields": fields}), (_("Sending"), {"fields": details})]

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        field = super().formfield_for_dbfield(db_field, request, **kwargs)
        if field and db_field.name in ["subject", "summary", "body_md"]:
            # The language can change while the form is open.
            field.widget.attrs["dir"] = "auto"
        return field

    def has_change_permission(self, request, obj=None):
        is_open = not isinstance(obj, Newsletter) or obj.status == Newsletter.Status.DRAFT
        return super().has_change_permission(request, obj) and is_open

    def has_delete_permission(self, request, obj=None):
        """A sent one stays: its emails have links to it, and the hourly limit counts them."""
        is_open = not isinstance(obj, Newsletter) or obj.status == Newsletter.Status.DRAFT
        return super().has_delete_permission(request, obj) and is_open

    def has_send_permission(self, request, object_id=None):
        return super().has_change_permission(request)

    def get_actions(self, request):
        # Deleting many at once would not look at each newsletter.
        actions = super().get_actions(request)
        actions.pop("delete_selected", None)
        return actions

    def get_actions_detail(self, request, object_id):
        newsletter = Newsletter.objects.filter(pk=object_id).first()
        names = list(self.BUTTONS[newsletter.status]) if newsletter else []
        if "send_failed_again" in names and not self.count(newsletter, Delivery.Status.FAILED):
            names.remove("send_failed_again")
        prefix = f"{self.opts.app_label}_{self.opts.model_name}_"
        return [
            item
            for item in super().get_actions_detail(request, object_id)
            if item.action_name.removeprefix(prefix) in names
        ]

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        _html, warnings = render_body(obj)
        for warning in warnings:
            messages.warning(request, warning)

    def back_to(self, object_id):
        # The dialog sends its form in the background. This makes the browser load the page again.
        url = reverse("admin:core_newsletter_change", args=[object_id])
        return HttpResponse(headers={"HX-Redirect": url})

    @action(
        description=_("Send a test to myself"),
        icon="outgoing_mail",
        permissions=["send"],
        url_path="send-test",
        dialog={
            "title": _("Send a test to myself"),
            "description": _("The last saved version is sent. Save your changes first."),
            "form_class": TestDialog,
            "form_submit_text": _("Send"),
        },
    )
    def send_test(self, request, form, object_id):
        newsletter, address = get_object_or_404(Newsletter, pk=object_id), test_address(request)
        if not address:
            text = _("Write your email in your user account first. Nothing was sent.")
            messages.error(request, text)
            return self.back_to(object_id)
        try:
            build_test(newsletter, address).send()
        except Exception as error:
            text = _("The test was not sent, because of a problem with the mail server (%s).")
            messages.error(request, text % type(error).__name__)
        else:
            messages.success(request, _("The test was sent to %s.") % address)
        return self.back_to(object_id)

    @action(
        description=_("Send to all"),
        icon="send",
        permissions=["send"],
        url_path="send-to-all",
        dialog={
            "title": _("Send to all"),
            "description": _(
                "The last saved version is sent. After this, the newsletter cannot be changed, "
                "stopped or sent again."
            ),
            "form_class": SendDialog,
            "form_submit_text": _("Send to all"),
        },
    )
    def send_to_all(self, request, form, object_id):
        try:
            count = queue(get_object_or_404(Newsletter, pk=object_id))
        except CannotSend as error:
            problems = " ".join(str(problem) for problem in error.problems)
            messages.error(request, f"{REFUSED[error.reason]} {problems}".strip())
        else:
            text = ngettext(
                "The newsletter is in the queue for %(count)s subscriber.",
                "The newsletter is in the queue for %(count)s subscribers.",
                count,
            )
            messages.success(request, text % {"count": format_digits(count)})
        return self.back_to(object_id)

    @action(
        description=_("Try the failed ones again"),
        icon="refresh",
        permissions=["send"],
        url_path="try-again",
        dialog={
            "title": _("Try the failed ones again"),
            "description": _(
                "Only the failed emails go back to the queue. People who unsubscribed are left "
                "out. An address that was refused less than an hour ago waits until the hour is "
                "over."
            ),
            "form_class": TryAgainDialog,
            "form_submit_text": _("Try again"),
        },
    )
    def send_failed_again(self, request, form, object_id):
        count = try_again(get_object_or_404(Newsletter, pk=object_id))
        text = ngettext(
            "%(count)s email is in the queue again.",
            "%(count)s emails are in the queue again.",
            count,
        )
        messages.success(request, text % {"count": format_digits(count)})
        return self.back_to(object_id)

    def count(self, newsletter, status):
        return newsletter.deliveries.filter(status=status).count()

    @display(
        description=_("status"),
        ordering="status",
        label={
            Newsletter.Status.DRAFT: "info",
            Newsletter.Status.QUEUED: "warning",
            Newsletter.Status.SENT: "primary",
        },
    )
    def status_text(self, obj):
        return obj.status, obj.get_status_display()

    @admin.display(description=_("emails"))
    def progress(self, obj):
        numbers = [(status.label, self.count(obj, status)) for status in Delivery.Status]
        texts = [f"{label}: {format_digits(count)}" for label, count in numbers if count]
        return _(", ").join(texts) or None

    @admin.display(description=_("in the browser"))
    def web_page(self, obj):
        url = in_language(
            obj.language, lambda: reverse("core:newsletter_web", args=[obj.public_id])
        )
        return format_html(
            '<a href="{}" target="_blank" class="underline">{}</a>', url, _("See the newsletter")
        )

    @admin.display(description=_("sending started at"), ordering="queued_at")
    def started(self, obj):
        return format_datetime(obj.queued_at) if obj.queued_at else None

    @admin.display(description=_("sending finished at"))
    def finished(self, obj):
        return format_datetime(obj.finished_at) if obj.finished_at else None
