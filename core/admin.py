from django.contrib import admin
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
