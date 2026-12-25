from django.contrib import admin
from django.contrib.admin.utils import unquote
from django.utils.html import format_html
from django.utils.translation import gettext_lazy as _
from django.utils.translation import ngettext
from unfold.admin import ModelAdmin
from unfold.decorators import display

from core.admin import OrderedItemAdmin
from core.formatting import format_datetime, format_digits, get_direction
from core.templatetags.icons import icon

from .models import ContactMessage, Service, mailto


@admin.register(ContactMessage)
class ContactMessageAdmin(ModelAdmin):
    """The messages of the visitors. They can be read and deleted, and nobody can write in them."""

    menu_icon = "mail"
    # The code of the IP address is left out on purpose: it says nothing to a person.
    fields = [
        "subject",
        "name_text",
        "email_link",
        "phone_text",
        "language",
        "received_text",
        "body_text",
    ]
    readonly_fields = fields
    list_display = ["name_text", "subject", "email_text", "received_text", "status_text"]
    list_filter = ["is_read"]
    search_fields = ["name", "email", "phone", "subject", "body"]
    actions = ["mark_as_unread"]

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def get_menu_badge(self, request):
        """Return the number of unread messages for the menu, or nothing if there are none."""
        count = ContactMessage.objects.filter(is_read=False).count()
        return format_digits(count) if count else ""

    def change_view(self, request, object_id, form_url="", extra_context=None):
        # Before the page is made, so that the number in the menu is already right.
        message = self.get_object(request, unquote(object_id)) if request.method == "GET" else None
        if message and self.has_view_permission(request, message) and not message.is_read:
            message.is_read = True
            message.save(update_fields=["is_read"])
        return super().change_view(request, object_id, form_url, extra_context)

    @admin.action(description=_("Mark as unread"))
    def mark_as_unread(self, request, queryset):
        count = queryset.update(is_read=False)
        self.message_user(
            request,
            ngettext(
                "%(count)s message is marked as unread.",
                "%(count)s messages are marked as unread.",
                count,
            )
            % {"count": format_digits(count)},
        )

    # `bdi` and `dir` keep a Latin name, an address and a number in their own direction.

    @admin.display(description=_("sender name"), ordering="name")
    def name_text(self, obj):
        return format_html("<bdi>{}</bdi>", obj.name)

    @admin.display(description=_("sender email"), ordering="email")
    def email_text(self, obj):
        return format_html('<span dir="ltr">{}</span>', obj.email)

    @admin.display(description=_("sender email"))
    def email_link(self, obj):
        return format_html(
            '<a href="{}" dir="ltr" class="underline">{}</a>', mailto(obj.email), obj.email
        )

    @admin.display(description=_("sender phone"))
    def phone_text(self, obj):
        return format_html('<span dir="ltr">{}</span>', obj.phone) if obj.phone else None

    @admin.display(description=_("received at"), ordering="created_at")
    def received_text(self, obj):
        return format_datetime(obj.created_at)

    @display(description=_("status"), ordering="is_read", label={False: "primary", True: "info"})
    def status_text(self, obj):
        return obj.is_read, obj.get_is_read_display()

    @admin.display(description=_("message text"))
    def body_text(self, obj):
        return format_html(
            '<div class="visitor-text" dir="{}">{}</div>', get_direction(obj.body), obj.body
        )


@admin.register(Service)
class ServiceAdmin(OrderedItemAdmin):
    menu_icon = "design_services"
    list_texts = ["icon_image", "title"]
    list_display_links = ["title"]
    detail_fields = ["icon"]
    radio_fields = {"icon": admin.HORIZONTAL}

    def formfield_for_choice_field(self, db_field, request, **kwargs):
        field = super().formfield_for_choice_field(db_field, request, **kwargs)
        if db_field.name == "icon":
            # Choose by the picture, and not only by its name.
            field.choices = [
                (name, format_html('{}<span class="icon-name">{}</span>', icon(name), label))
                for name, label in Service.Icon.choices
            ]
        return field

    @admin.display(description=_("icon"))
    def icon_image(self, obj):
        return format_html(
            '{}<span class="sr-only">{}</span>', icon(obj.icon), obj.get_icon_display()
        )
