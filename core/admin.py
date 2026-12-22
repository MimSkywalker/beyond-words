from django import forms
from django.contrib import admin, messages
from django.db import models
from django.shortcuts import redirect
from django.utils.translation import gettext_lazy as _
from modeltranslation.admin import TranslationAdmin

from .models import SiteSettings


@admin.register(SiteSettings)
class SiteSettingsAdmin(TranslationAdmin):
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


class ContentAdmin(TranslationAdmin):
    """Base of the admin pages for every `ContentModel`."""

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
