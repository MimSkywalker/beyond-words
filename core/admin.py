from django import forms
from django.contrib import admin, messages
from django.db import models
from django.shortcuts import redirect
from django.utils.html import format_html
from django.utils.translation import gettext_lazy as _
from modeltranslation.admin import TranslationAdmin

from .models import MediaImage, SiteSettings
from .rerender import rerender_links_after_commit
from .sections import SECTIONS


class UpdateLinksMixin:
    """After a change that other texts can show, update the links and images in those texts."""

    # Only a change of these fields can make a link or an image different.
    link_fields = ()

    def save_model(self, request, obj, form, change):
        super().save_model(request, obj, form, change)
        if not change or set(self.link_fields) & set(form.changed_data):
            rerender_links_after_commit(request)

    def delete_model(self, request, obj):
        super().delete_model(request, obj)
        rerender_links_after_commit(request)

    def delete_queryset(self, request, queryset):
        super().delete_queryset(request, queryset)
        rerender_links_after_commit(request)


@admin.register(SiteSettings)
class SiteSettingsAdmin(UpdateLinksMixin, TranslationAdmin):
    link_fields = [section.flag for section in SECTIONS if section.flag]
    # A link typed without "https://" gets it, instead of the old "http://".
    formfield_overrides = {models.URLField: {"assume_scheme": "https"}}
    fieldsets = [
        (_("Name and introduction"), {"fields": ["site_name", "tagline", "intro", "photo"]}),
        (_("Homepage"), {"fields": ["hero_title", "hero_subtitle"]}),
        (_("Contact details"), {"fields": ["email", "phone", "footer_text"]}),
        (
            _("Social links"),
            {
                "fields": [
                    "telegram_url",
                    "instagram_url",
                    "linkedin_url",
                    "google_scholar_url",
                    "researchgate_url",
                ]
            },
        ),
        (
            _("Site sections"),
            {
                "description": _("A section that is off is not in the menu and cannot be opened."),
                "fields": [
                    "show_resume",
                    "show_publications",
                    "show_school",
                    "show_journal",
                    "show_contact",
                ],
            },
        ),
    ]

    def has_add_permission(self, request):
        return super().has_add_permission(request) and not SiteSettings.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False

    def changelist_view(self, request, extra_context=None):
        """Open the form directly, because a list with one row is useless."""
        if SiteSettings.objects.exists():
            return redirect("admin:core_sitesettings_change", 1)
        return redirect("admin:core_sitesettings_add")


class MediaImageForm(forms.ModelForm):
    def clean(self):
        cleaned_data = super().clean()
        name = MediaImage.clean_name(cleaned_data.get("name"))
        image = cleaned_data.get("image")
        # Fill the empty name here, so that a repeated name gives an error next to the field.
        if "name" in cleaned_data:
            cleaned_data["name"] = name or MediaImage.name_from_file(image.name if image else "")
        return cleaned_data


@admin.register(MediaImage)
class MediaImageAdmin(UpdateLinksMixin, TranslationAdmin):
    link_fields = ["name", "image", "caption_fa", "caption_en", "alt_fa", "alt_en"]
    form = MediaImageForm
    fields = ["image", "preview", "name", "code_to_copy", "caption", "alt"]
    readonly_fields = ["preview", "code_to_copy"]
    list_display = ["preview", "name", "code_to_copy", "caption"]
    list_display_links = ["preview", "name"]
    search_fields = ["name", "caption_fa", "caption_en"]

    @admin.display(description=_("preview"))
    def preview(self, obj):
        if not obj.image:
            return ""
        return format_html(
            '<img src="{}" alt="" width="96" style="height: auto" loading="lazy">', obj.image.url
        )

    @admin.display(description=_("code for the text"))
    def code_to_copy(self, obj):
        # One click selects all of it.
        return format_html(
            '<code dir="ltr" style="user-select: all">{}</code>', obj.embed_code if obj.pk else ""
        )


class ContentAdminForm(forms.ModelForm):
    def clean(self):
        cleaned_data = super().clean()
        is_new = self.instance.pk is None
        slug = cleaned_data.get("slug")
        # The browser fills the slug from the English title. Clear such a slug, so that
        # saving makes it again and adds a number if another item already has it.
        if is_new and slug and slug == self._meta.model.slug_from(cleaned_data.get("title_en")):
            cleaned_data["slug"] = ""
        return cleaned_data


class ContentAdmin(UpdateLinksMixin, TranslationAdmin):
    """Base of the admin pages for every `ContentModel`."""

    link_fields = ["title_fa", "title_en", "slug", "status", "published_at", "show_in_english"]
    form = ContentAdminForm
    prepopulated_fields = {"slug": ("title_en",)}
    list_display = ["title", "status", "published_at", "show_in_english"]
    list_filter = ["status", "show_in_english"]
    search_fields = ["title_fa", "title_en"]
    date_hierarchy = "published_at"

    def save_model(self, request, obj, form, change):
        if change and "slug" in form.changed_data and obj.is_published:
            messages.warning(
                request,
                _("The address of a published item changed. Old links to it no longer work."),
            )
        super().save_model(request, obj, form, change)
        for warning in obj.text_warnings:
            messages.warning(request, warning)
