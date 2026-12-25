import re
import unicodedata

from django.conf import settings
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.db.models.functions import Lower
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver
from django.utils import timezone
from django.utils.text import slugify
from django.utils.translation import gettext
from django.utils.translation import gettext_lazy as _

from .fields import PreparedImageField
from .markdown import render_markdown
from .markdown.links import IMAGE_NAME


class SiteSettings(models.Model):
    """The one row of texts, contact details and switches that the whole site uses."""

    CACHE_KEY = "core.site_settings"
    # Each server process has its own cache. This is the longest time
    # that another process can still show the old values after a change.
    CACHE_SECONDS = 60

    site_name = models.CharField(_("site name"), max_length=100, blank=True)
    tagline = models.CharField(
        _("tagline"), max_length=200, blank=True, help_text=_("The short line under the site name.")
    )
    intro = models.TextField(_("short introduction"), blank=True)
    photo = PreparedImageField(_("photo"), upload_to="site", blank=True)
    hero_title = models.CharField(_("homepage main sentence"), max_length=200, blank=True)
    hero_subtitle = models.CharField(_("homepage second sentence"), max_length=300, blank=True)
    footer_text = models.CharField(_("footer text"), max_length=200, blank=True)

    email = models.EmailField(
        _("public email"),
        blank=True,
        help_text=_("Visitors see this address on the site. If it is empty, no email is shown."),
    )
    # Never shown on the site.
    message_email = models.EmailField(
        _("email for receiving messages"),
        blank=True,
        help_text=_(
            "Messages of the contact form are sent to this address. Visitors do not see it. "
            "If it is empty, they are sent to the public email. "
            "If both are empty, messages are only in this panel."
        ),
    )
    phone = models.CharField(
        _("phone"),
        max_length=30,
        blank=True,
        help_text=_(
            "Write the number with the country code, such as "
            '<span dir="ltr">+98 000 000 0000</span>. It is shown on the site.'
        ),
    )

    telegram_url = models.URLField(_("Telegram link"), blank=True)
    instagram_url = models.URLField(_("Instagram link"), blank=True)
    linkedin_url = models.URLField(_("LinkedIn link"), blank=True)
    google_scholar_url = models.URLField(_("Google Scholar link"), blank=True)
    researchgate_url = models.URLField(_("ResearchGate link"), blank=True)

    show_resume = models.BooleanField(_("show the résumé"), default=False)
    show_publications = models.BooleanField(_("show the publications"), default=False)
    show_school = models.BooleanField(_("show the linguistics school"), default=False)
    show_journal = models.BooleanField(_("show the journal"), default=False)
    show_contact = models.BooleanField(_("show the contact page"), default=False)

    class Meta:
        verbose_name = _("site settings")
        verbose_name_plural = _("site settings")
        constraints = [
            models.CheckConstraint(condition=models.Q(id=1), name="core_only_one_site_settings"),
        ]

    def __str__(self):
        return gettext("site settings")

    def save(self, *args, **kwargs):
        self.pk = 1
        super().save(*args, **kwargs)

    @property
    def display_name(self):
        return self.site_name or gettext("Fateme Ebrahimipur")

    @property
    def phone_link(self):
        """The phone number for a tel: link: only Latin digits, and the + at the start."""
        digits = "".join(str(int(char)) for char in self.phone if char.isdecimal())
        return f"+{digits}" if digits and self.phone.strip().startswith("+") else digits

    @classmethod
    def load(cls):
        """Return the settings, or unsaved default ones if nothing was saved yet."""
        site_settings = cache.get(cls.CACHE_KEY)
        if site_settings is None:
            site_settings = cls.objects.filter(pk=1).first() or cls(pk=1)
            cache.set(cls.CACHE_KEY, site_settings, cls.CACHE_SECONDS)
        return site_settings


@receiver([post_save, post_delete], sender=SiteSettings)
def clear_site_settings_cache(**kwargs):
    cache.delete(SiteSettings.CACHE_KEY)
    # Again after the commit: until then, another request can put the old values back.
    transaction.on_commit(lambda: cache.delete(SiteSettings.CACHE_KEY))


class TimeStampedModel(models.Model):
    created_at = models.DateTimeField(_("created at"), auto_now_add=True)
    updated_at = models.DateTimeField(_("last change"), auto_now=True)

    class Meta:
        abstract = True


class MediaImageQuerySet(models.QuerySet):
    def with_name(self, name):
        return self.filter(name__iexact=MediaImage.clean_name(name)).first()


class MediaImage(TimeStampedModel):
    """A picture of the image library, used in a text with ![[name]]."""

    # These characters have a meaning inside ![[...]].
    FORBIDDEN = r"[\[\]|/\\]"

    name = models.CharField(
        _("name"),
        max_length=200,
        blank=True,
        help_text=_(
            "The name you use in the text, such as photo.jpg. "
            "Leave it empty to use the name of the uploaded file."
        ),
    )
    image = PreparedImageField(
        _("image"), upload_to="library", width_field="width", height_field="height"
    )
    caption = models.CharField(
        _("caption"), max_length=300, blank=True, help_text=_("The line shown under the image.")
    )
    alt = models.CharField(
        _("description for blind visitors"),
        max_length=300,
        blank=True,
        help_text=_("Say in one sentence what is in the image. Screen readers read it aloud."),
    )
    # These come after the image, so that they are saved with the size of the prepared file.
    width = models.PositiveIntegerField(editable=False, null=True)
    height = models.PositiveIntegerField(editable=False, null=True)

    objects = MediaImageQuerySet.as_manager()

    class Meta:
        verbose_name = _("image")
        verbose_name_plural = _("image library")
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                Lower("name"),
                name="core_unique_image_name",
                violation_error_message=_("Another image already has this name."),
            ),
        ]

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        self.name = self.clean_name(self.name) or self.name_from_file(self.image.name)
        super().save(*args, **kwargs)

    def clean(self):
        super().clean()
        self.name = self.clean_name(self.name)
        if re.search(self.FORBIDDEN, self.name):
            raise ValidationError({"name": _("The name cannot have [ ] | / or \\ in it.")})
        if self.name and not IMAGE_NAME.search(self.name):
            raise ValidationError(
                {"name": _("The name must end like an image file, for example .jpg or .png.")}
            )

    @staticmethod
    def clean_name(name):
        """Write the same visible name always in the same way."""
        return " ".join(unicodedata.normalize("NFC", name or "").split())

    @classmethod
    def name_from_file(cls, file_name):
        name = (file_name or "").replace("\\", "/").rpartition("/")[2]
        return cls.clean_name(re.sub(cls.FORBIDDEN, "-", name))

    @property
    def embed_code(self):
        return f"![[{self.name}]]"


class PublishableQuerySet(models.QuerySet):
    def published(self):
        return self.filter(
            status=PublishableModel.Status.PUBLISHED, published_at__lte=timezone.now()
        )


class PublishableModel(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", _("Draft")
        PUBLISHED = "published", _("Published")

    status = models.CharField(
        _("status"), max_length=10, choices=Status.choices, default=Status.DRAFT
    )
    published_at = models.DateTimeField(
        _("publication date"),
        null=True,
        blank=True,
        help_text=_(
            "Leave it empty to use the moment of publishing. "
            "With a date in the future, the item stays hidden until then."
        ),
    )

    class Meta:
        abstract = True

    def save(self, *args, **kwargs):
        if self.status == self.Status.PUBLISHED and self.published_at is None:
            self.published_at = timezone.now()
        super().save(*args, **kwargs)

    @property
    def is_published(self):
        return (
            self.status == self.Status.PUBLISHED
            and self.published_at is not None
            and self.published_at <= timezone.now()
        )


class EnglishVisibilityQuerySet(models.QuerySet):
    def visible_in(self, language):
        """Everything is visible in Persian, and only the checked items in English."""
        return self.filter(show_in_english=True) if language == "en" else self


class EnglishVisibilityMixin(models.Model):
    # The box can be checked only when this field has text.
    ENGLISH_BODY_FIELD = "body_md_en"

    show_in_english = models.BooleanField(
        _("show in the English section"),
        default=False,
        help_text=_("You can check this only after writing the English text."),
    )

    class Meta:
        abstract = True

    def clean(self):
        super().clean()
        if self.show_in_english and not (getattr(self, self.ENGLISH_BODY_FIELD) or "").strip():
            raise ValidationError(
                {"show_in_english": _("Write the English text first, or uncheck this box.")}
            )

    def available_languages(self):
        return ["fa", "en"] if self.show_in_english else ["fa"]


class ContentQuerySet(PublishableQuerySet, EnglishVisibilityQuerySet):
    pass


class ContentModel(TimeStampedModel, PublishableModel, EnglishVisibilityMixin):
    """Base of everything Fateme writes: lessons, articles, news and so on.

    A subclass must define `get_absolute_url()` and register its translations
    with `core.translation.ContentTranslationOptions`.
    """

    title = models.CharField(_("title"), max_length=200)
    slug = models.SlugField(
        _("address"),
        max_length=100,
        unique=True,
        blank=True,
        help_text=_("Made from the English title. Better not to change it after publishing."),
    )
    summary = models.TextField(_("summary"), blank=True)
    body_md = models.TextField(_("text"), blank=True)
    cover = PreparedImageField(_("cover image"), upload_to="covers", blank=True)
    seo_title = models.CharField(
        _("title for search engines"),
        max_length=200,
        blank=True,
        help_text=_("If it is empty, the title is used."),
    )
    seo_description = models.TextField(
        _("description for search engines"),
        blank=True,
        help_text=_("If it is empty, the summary is used."),
    )

    # Calculated from the text when the item is saved, never typed by hand.
    body_html = models.TextField(editable=False, blank=True)
    toc = models.JSONField(editable=False, blank=True, default=list)
    word_count = models.PositiveIntegerField(editable=False, null=True)
    reading_time = models.PositiveSmallIntegerField(editable=False, null=True)
    has_math = models.BooleanField(editable=False, default=False)
    has_mermaid = models.BooleanField(editable=False, default=False)

    CALCULATED_FIELDS = (
        "body_html",
        "toc",
        "word_count",
        "reading_time",
        "has_math",
        "has_mermaid",
    )

    # Messages about the text, filled when it is rendered. The admin shows them.
    text_warnings = ()

    objects = ContentQuerySet.as_manager()

    class Meta:
        abstract = True
        ordering = ["-published_at", "-created_at"]

    def __str__(self):
        return self.title

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = self.make_unique_slug()
        update_fields = kwargs.get("update_fields")
        if update_fields is None:
            self.render_texts()
        elif any(name.startswith("body_md") for name in update_fields):
            self.render_texts()
            kwargs["update_fields"] = {*update_fields, *self.calculated_values()}
        super().save(*args, **kwargs)

    def render_texts(self, index=None):
        """Fill the calculated fields of every language from its Markdown text."""
        # These modules need the models of this one.
        from .finder import SiteFinder

        finder, warnings = SiteFinder(current=self, index=index), {}
        for language, _name in settings.LANGUAGES:
            result = render_markdown(getattr(self, f"body_md_{language}"), language, finder)
            warnings.update({str(warning): warning for warning in result.warnings})
            values = {"body_html": result.html} | {
                name: getattr(result, name) for name in self.CALCULATED_FIELDS[1:]
            }
            for name, value in values.items():
                setattr(self, f"{name}_{language}", value)
        self.text_warnings = list(warnings.values())

    def calculated_values(self):
        """Return the calculated fields as they are stored, with their column names."""
        columns = [
            f"{name}_{language}"
            for name in self.CALCULATED_FIELDS
            for language, _name in settings.LANGUAGES
        ]
        return {column: getattr(self, column) for column in columns}

    def clean(self):
        super().clean()
        if self.title_en and not self.slug and not slugify(self.title_en):
            raise ValidationError({"title_en": _("The English title needs Latin letters.")})

    @classmethod
    def slug_from(cls, title_en):
        max_length = cls._meta.get_field("slug").max_length
        return slugify(title_en or "")[:max_length].strip("-")

    def make_unique_slug(self):
        base = self.slug_from(self.title_en)
        if not base:
            raise ValueError("An English title with Latin letters is needed to make the slug.")
        max_length = self._meta.get_field("slug").max_length
        others = type(self)._default_manager.exclude(pk=self.pk)
        slug, number = base, 1
        while others.filter(slug=slug).exists():
            number += 1
            suffix = f"-{number}"
            slug = base[: max_length - len(suffix)] + suffix
        return slug

    # The translated fields never fall back to Persian here,
    # so these two only use text of the current language.
    @property
    def page_title(self):
        return self.seo_title.strip() or self.title

    @property
    def meta_description(self):
        return self.seo_description.strip() or self.summary.strip()


def has_text(value):
    return bool((value or "").strip())


class OrderedItemQuerySet(models.QuerySet):
    def visible_in(self, language):
        """Everything is visible in Persian, and only the translated items in English."""
        if language != "en":
            return self
        return self.filter(
            **{f"{name}_en__regex": r"\S" for name in self.model.required_texts},
        )


class OrderedItem(models.Model):
    """Base of short items in an order set by hand, such as those of the résumé.

    An item needs no switch for English: it is there when all its required texts are translated.
    """

    class EnglishStatus(models.TextChoices):
        SHOWN = "shown", _("Shown")
        INCOMPLETE = "incomplete", _("Shown, but incomplete")
        HIDDEN = "hidden", _("Not shown")

    # The translated fields. Persian needs the required ones, and so does the English page.
    required_texts = ()
    optional_texts = ()

    # Set by dragging in the admin. A new item goes to the end.
    order = models.PositiveIntegerField(_("order"))

    objects = OrderedItemQuerySet.as_manager()

    class Meta:
        abstract = True
        ordering = ["order", "pk"]

    def __str__(self):
        return getattr(self, self.required_texts[0])

    def save(self, *args, **kwargs):
        if self.order is None:
            last = type(self).objects.aggregate(last=models.Max("order"))["last"]
            self.order = 0 if last is None else last + 1
        super().save(*args, **kwargs)

    @property
    def english_status(self):
        if not all(has_text(getattr(self, f"{name}_en")) for name in self.required_texts):
            return self.EnglishStatus.HIDDEN
        is_missing = any(
            has_text(getattr(self, f"{name}_fa")) and not has_text(getattr(self, f"{name}_en"))
            for name in self.optional_texts
        )
        return self.EnglishStatus.INCOMPLETE if is_missing else self.EnglishStatus.SHOWN
