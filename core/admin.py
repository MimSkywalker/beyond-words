from django import forms
from django.conf import settings
from django.contrib import admin, messages
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.contrib.auth.models import Group, User
from django.db import models
from django.http import HttpResponse
from django.shortcuts import redirect
from django.urls import reverse
from django.utils.html import format_html
from django.utils.text import capfirst
from django.utils.translation import gettext_lazy as _
from modeltranslation.admin import TranslationAdmin, TranslationGenericStackedInline
from modeltranslation.fields import TranslationField
from unfold.admin import GenericStackedInline, ModelAdmin
from unfold.decorators import action
from unfold.forms import AdminPasswordChangeForm, UserChangeForm, UserCreationForm

from .editor import MarkdownEditorWidget
from .formatting import format_date, format_digits
from .models import Author, FAQItem, MediaImage, SiteSettings, Topic
from .rerender import rerender_content, rerender_links_after_commit
from .sections import SECTIONS


class LanguageLabelsMixin:
    """Write the language of a translated field in words, instead of "[fa]" and "[en]".

    An English text is also written from left to right.
    """

    # Off in a form where every language has its own tab.
    show_language_in_labels = True

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        field = super().formfield_for_dbfield(db_field, request, **kwargs)
        if field and isinstance(db_field, TranslationField):
            field.label = capfirst(db_field.translated_field.verbose_name)
            if self.show_language_in_labels:
                language = dict(settings.LANGUAGES)[db_field.language]
                field.label = f"{field.label} ({language})"
            # Not a file to upload, for example.
            if db_field.language == "en" and isinstance(
                field.widget, forms.TextInput | forms.Textarea
            ):
                field.widget.attrs["dir"] = "ltr"
        return field


class LeftToRightMixin:
    """Write addresses and phone numbers from left to right, also in the Persian panel."""

    left_to_right_fields = []

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        field = super().formfield_for_dbfield(db_field, request, **kwargs)
        if field and db_field.name in self.left_to_right_fields:
            field.widget.attrs["dir"] = "ltr"
        return field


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

    # A dialog, so that the change is made by a POST request and not by opening a link.
    @action(
        description=_("Update all texts"),
        icon="refresh",
        permissions=["change"],
        url_path="update-all-texts",
        dialog={
            "title": _("Update all texts"),
            "description": _(
                "Links and images in all texts are made again, for example after a scheduled "
                "item is published. What you wrote does not change."
            ),
            "form_submit_text": _("Update"),
        },
    )
    def update_all_texts(self, request, form):
        result = rerender_content()
        messages.success(
            request,
            _("%(checked)s texts were checked and %(changed)s of them changed.")
            % {
                "checked": format_digits(result.checked),
                "changed": format_digits(result.changed),
            },
        )
        if result.failed:
            messages.error(
                request, _("These texts could not be updated: %s") % ", ".join(result.failed)
            )
        # The dialog sends its form in the background. This makes the browser load the list again.
        opts = self.model._meta
        url = reverse(f"admin:{opts.app_label}_{opts.model_name}_changelist")
        return HttpResponse(headers={"HX-Redirect": url})


class SingleRowMixin:
    """For a model with only one row: no list, no second row, and no deleting."""

    def has_add_permission(self, request):
        return super().has_add_permission(request) and not self.model.objects.exists()

    def has_delete_permission(self, request, obj=None):
        return False

    def changelist_view(self, request, extra_context=None):
        """Open the form directly, because a list with one row is useless."""
        name = f"admin:{self.opts.app_label}_{self.opts.model_name}"
        if self.model.objects.exists():
            return redirect(f"{name}_change", 1)
        return redirect(f"{name}_add")


@admin.register(SiteSettings)
class SiteSettingsAdmin(
    SingleRowMixin,
    UpdateLinksMixin,
    LeftToRightMixin,
    LanguageLabelsMixin,
    ModelAdmin,
    TranslationAdmin,
):
    menu_icon = "tune"
    left_to_right_fields = ["email", "message_email", "phone", "podcast_owner_email"]
    link_fields = [section.flag for section in SECTIONS if section.flag]
    # A link typed without "https://" gets it, instead of the old "http://".
    formfield_overrides = {models.URLField: {"assume_scheme": "https"}}
    fieldsets = [
        (_("Name and introduction"), {"fields": ["site_name", "tagline", "intro", "photo"]}),
        (
            _("Homepage"),
            {
                "description": _(
                    "The two lines about you on the homepage come from your profile: open "
                    "“authors” in the menu, choose your name, and change the name, the short role "
                    "and the field of study."
                ),
                "fields": ["hero_title", "hero_subtitle", "show_podcast_on_home"],
            },
        ),
        (_("Contact details"), {"fields": [("email", "message_email"), "phone", "footer_text"]}),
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
            _("Podcast"),
            {
                "fields": [
                    "podcast_name",
                    "podcast_description",
                    "podcast_cover",
                    "podcast_category",
                    "podcast_owner_email",
                    "podcast_castbox_url",
                    "podcast_telegram_url",
                    "podcast_apple_podcasts_url",
                    "podcast_spotify_url",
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
class MediaImageAdmin(UpdateLinksMixin, LanguageLabelsMixin, ModelAdmin, TranslationAdmin):
    menu_icon = "image"
    actions_list = ["update_all_texts"]
    link_fields = ["name", "image", "caption_fa", "caption_en", "alt_fa", "alt_en"]
    form = MediaImageForm
    fields = ["image", "preview", "name", "code_to_copy", "caption", "alt"]
    readonly_fields = ["preview", "code_to_copy"]
    list_display = ["preview", "name", "code_to_copy", "caption"]
    list_display_links = ["preview", "name"]
    search_fields = ["name", "caption_fa", "caption_en"]

    class Media:
        js = ["js/copy-code.js"]

    @admin.display(description=_("preview"))
    def preview(self, obj):
        if not obj.image:
            return ""
        return format_html(
            '<img src="{}" alt="" width="96" style="height: auto" loading="lazy">', obj.image.url
        )

    @admin.display(description=_("code for the text"))
    def code_to_copy(self, obj):
        if not obj.pk:
            return ""
        # One click selects all of the code. Selecting it with the mouse in a table can also
        # copy an invisible tab, so the button is the safe way.
        return format_html(
            '<span class="copy-code"><code dir="ltr" style="user-select: all">{code}</code>'
            '<button type="button" aria-live="polite" data-copy="{code}" data-copied="{copied}" '
            'data-failed="{failed}">{copy}</button></span>',
            code=obj.embed_code,
            copy=_("Copy"),
            copied=_("Copied"),
            failed=_("Not copied"),
        )


class ContentAdminForm(forms.ModelForm):
    """For every model with an address that is made from its English title or name."""

    def clean(self):
        cleaned_data = super().clean()
        model = self._meta.model
        is_new = self.instance.pk is None
        slug = cleaned_data.get("slug")
        # The browser fills the slug from the English title. Clear such a slug, so that
        # saving makes it again and adds a number if another item already has it.
        if is_new and slug and slug == model.slug_from(cleaned_data.get(model.SLUG_SOURCE)):
            cleaned_data["slug"] = ""
        return cleaned_data


class ContentAdmin(UpdateLinksMixin, LanguageLabelsMixin, ModelAdmin, TranslationAdmin):
    """Base of the admin pages for every `ContentModel`.

    A subclass adds its own fields to `general_fields` or `translated_fields`.
    """

    general_fields = [
        "status",
        "published_at",
        "published_date",
        "show_in_english",
        "slug",
        "cover",
        "last_change",
    ]
    # Each of these is in the tab of every language.
    translated_fields = ["title", "summary", "body_md", "seo_title", "seo_description"]
    # The ones that are written in Markdown.
    markdown_fields = ["body_md"]
    show_language_in_labels = False

    link_fields = ["title_fa", "title_en", "slug", "status", "published_at", "show_in_english"]
    form = ContentAdminForm
    prepopulated_fields = {"slug": ("title_en",)}
    readonly_fields = ["published_date", "last_change"]
    list_display = ["title", "status", "published_date", "show_in_english"]
    list_filter = ["status", "show_in_english"]
    search_fields = ["title_fa", "title_en"]
    actions_list = ["update_all_texts"]

    def get_fieldsets(self, request, obj=None):
        tabs = [(_("Publishing"), self.general_fields)] + [
            (name, [f"{field}_{language}" for field in self.translated_fields])
            for language, name in settings.LANGUAGES
        ]
        return [(title, {"classes": ["tab"], "fields": list(fields)}) for title, fields in tabs]

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        field = super().formfield_for_dbfield(db_field, request, **kwargs)
        if (
            field
            and isinstance(db_field, TranslationField)
            and db_field.translated_field.name in self.markdown_fields
        ):
            pk = request.resolver_match.kwargs.get("object_id")
            field.widget = MarkdownEditorWidget(
                language=db_field.language,
                item=f"{self.model._meta.label_lower}:{pk}" if pk else "",
            )
        if field and db_field.name == "cover":
            # The ratio of the cards and of the top of a page.
            field.help_text = _(
                "Best size: a horizontal picture of 1600 by 816 pixels. The edges of a square or "
                "tall picture are cut."
            )
        return field

    @admin.display(description=_("publication date (Jalali)"), ordering="published_at")
    def published_date(self, obj):
        return format_date(obj.published_at) if obj.published_at else None

    @admin.display(description=_("last change"), ordering="updated_at")
    def last_change(self, obj):
        return format_date(obj.updated_at) if obj.updated_at else None

    def save_model(self, request, obj, form, change):
        if change and "slug" in form.changed_data and obj.is_published:
            messages.warning(
                request,
                _("The address of a published item changed. Old links to it no longer work."),
            )
        super().save_model(request, obj, form, change)
        for warning in obj.text_warnings:
            messages.warning(request, warning)

    def save_formset(self, request, form, formset, change):
        """Show the messages about the texts under the item too, such as the answers."""
        super().save_formset(request, form, formset, change)
        for row in [*formset.new_objects, *(row for row, _fields in formset.changed_objects)]:
            for warning in getattr(row, "text_warnings", ()):
                messages.warning(request, warning)


class OrderedItemAdmin(LanguageLabelsMixin, ModelAdmin, TranslationAdmin):
    """Base of the admin pages of every `OrderedItem`.

    A subclass sets `list_texts`, the columns of the list, and `detail_fields`,
    the fields without a translation.
    """

    list_texts = []
    detail_fields = []
    show_language_in_labels = False

    # Dragging a row only fills in the hidden numbers of the rows that are on the page, and the
    # "Save" button stores them. So the list is always complete and in its real order:
    # there are no filters, no search, no sorting by a column and no second page.
    ordering_field = "order"
    hide_ordering_field = True
    list_before_template = "core/admin_order_hint.html"
    list_per_page = 1000
    sortable_by = []

    def get_list_display(self, request):
        return [*self.list_texts, "english_status_text", self.ordering_field]

    def get_fieldsets(self, request, obj=None):
        texts = [*self.model.required_texts, *self.model.optional_texts]
        required = [self.model._meta.get_field(name) for name in self.model.required_texts]
        english_note = _("The English page shows this item when these are filled in: %s") % (
            _(", ").join(str(field.verbose_name) for field in required)
        )
        return [
            (_("Persian"), {"fields": [f"{name}_fa" for name in texts]}),
            (
                _("English"),
                {"fields": [f"{name}_en" for name in texts], "description": english_note},
            ),
            (_("Details"), {"fields": self.detail_fields}),
        ]

    @admin.display(description=_("in the English section"))
    def english_status_text(self, obj):
        return obj.english_status.label


class OrderedInlineMixin(LanguageLabelsMixin):
    """For the rows of an `OrderedItem` inside the form of another item.

    They are sorted by dragging. A row without a number goes to the end when it is saved.
    """

    extra = 0
    tab = True
    ordering_field = "order"
    hide_ordering_field = True

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        field = super().formfield_for_dbfield(db_field, request, **kwargs)
        if field and db_field.name == self.ordering_field:
            field.required = False
        return field


class FAQInline(OrderedInlineMixin, GenericStackedInline, TranslationGenericStackedInline):
    model = FAQItem
    fields = ["question_fa", "answer_fa", "question_en", "answer_en", "order"]


@admin.register(Topic)
class TopicAdmin(OrderedItemAdmin):
    menu_icon = "category"
    form = ContentAdminForm
    prepopulated_fields = {"slug": ("name_en",)}
    list_texts = ["name"]
    detail_fields = ["slug"]


@admin.register(Author)
class AuthorAdmin(LeftToRightMixin, LanguageLabelsMixin, ModelAdmin, TranslationAdmin):
    menu_icon = "badge"
    form = ContentAdminForm
    prepopulated_fields = {"slug": ("name_en",)}
    formfield_overrides = {models.URLField: {"assume_scheme": "https"}}
    left_to_right_fields = ["email"]
    list_display = ["name", "role"]
    search_fields = ["name_fa", "name_en"]
    fieldsets = [
        (
            _("Name and introduction"),
            {"fields": ["name", "role", "field_and_degree", "workplace", "bio", "photo", "slug"]},
        ),
        (
            _("Contact details"),
            {
                "fields": [
                    ("email", "show_email"),
                    "telegram_url",
                    "instagram_url",
                    "linkedin_url",
                    "google_scholar_url",
                    "researchgate_url",
                ]
            },
        ),
    ]

    def has_delete_permission(self, request, obj=None):
        """Fateme herself stays: new texts get her as their author."""
        is_default = obj is not None and obj.is_default
        return super().has_delete_permission(request, obj) and not is_default


# In this place, the newsletter comes after the other items of the menu.
from .newsletter import admin as newsletter_admin  # noqa: E402, F401

# There is one role on this site, so groups and single permissions only add noise.
admin.site.unregister(Group)
admin.site.unregister(User)


@admin.register(User)
class UserAdmin(LeftToRightMixin, BaseUserAdmin, ModelAdmin):
    menu_icon = "person"
    left_to_right_fields = ["email"]
    form = UserChangeForm
    add_form = UserCreationForm
    change_password_form = AdminPasswordChangeForm
    fieldsets = [
        (None, {"fields": ["username", "password"]}),
        (_("Name and email"), {"fields": ["first_name", "last_name", "email"]}),
        (_("Access"), {"fields": ["is_active", "is_staff", "is_superuser"]}),
    ]
    filter_horizontal = []
    list_display = ["username", "email", "is_active"]
    list_filter = []
