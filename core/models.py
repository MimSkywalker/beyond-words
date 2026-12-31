import re
import secrets
import unicodedata
import uuid

from django.conf import settings
from django.contrib.contenttypes.fields import GenericForeignKey
from django.contrib.contenttypes.models import ContentType
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.db.models.functions import Lower
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver
from django.utils import timezone
from django.utils.text import slugify
from django.utils.translation import gettext, pgettext_lazy
from django.utils.translation import gettext_lazy as _

from .fields import PreparedImageField
from .hero import validate_marked_word
from .markdown import render_markdown
from .markdown.links import IMAGE_NAME
from .validators import validate_podcast_cover


class SiteSettings(models.Model):
    """The one row of texts, contact details and switches that the whole site uses."""

    CACHE_KEY = "core.site_settings"
    # Each server process has its own cache. This is the longest time
    # that another process can still show the old values after a change.
    CACHE_SECONDS = 60

    class PodcastCategory(models.TextChoices):
        """Some of the categories of Apple Podcasts, which other apps use too.

        The part after the slash is a subcategory. The feed needs the English names.
        """

        EDUCATION = "Education", pgettext_lazy("podcast category", "Education")
        COURSES = "Education/Courses", _("Education: courses")
        LANGUAGE_LEARNING = "Education/Language Learning", _("Education: language learning")
        SCIENCE = "Science", _("Science")
        SOCIAL_SCIENCES = "Science/Social Sciences", _("Science: social sciences")
        SOCIETY = "Society & Culture", _("Society and culture")

    site_name = models.CharField(_("site name"), max_length=100, blank=True)
    tagline = models.CharField(
        _("tagline"), max_length=200, blank=True, help_text=_("The short line under the site name.")
    )
    intro = models.TextField(
        _("short introduction"),
        blank=True,
        help_text=_(
            "Only for search engines: they can show it under the address of the site. "
            "Visitors do not see it on the homepage."
        ),
    )
    photo = PreparedImageField(
        _("photo"),
        upload_to="site",
        blank=True,
        help_text=_("Shown on the homepage and in the résumé."),
    )
    hero_title = models.CharField(
        _("homepage main sentence"),
        max_length=200,
        blank=True,
        validators=[validate_marked_word],
        help_text=_(
            "To make one word orange, write two equal signs on each side of it, such as "
            '<span dir="ltr">==word==</span>.'
        ),
    )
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

    podcast_name = models.CharField(
        _("podcast name"),
        max_length=100,
        blank=True,
        help_text=_("If it is empty, the name of the linguistics school is used."),
    )
    podcast_description = models.TextField(
        _("podcast description"),
        blank=True,
        help_text=_("One or two sentences, for the podcast page and the podcast apps."),
    )
    podcast_cover = PreparedImageField(
        _("podcast cover"),
        upload_to="podcast",
        blank=True,
        validators=[validate_podcast_cover],
        help_text=_("A square JPG or PNG image, from 1400 to 3000 pixels on each side."),
    )
    podcast_category = models.CharField(
        _("podcast category"),
        max_length=50,
        choices=PodcastCategory.choices,
        default=PodcastCategory.EDUCATION,
    )
    podcast_owner_email = models.EmailField(
        _("email of the podcast owner"),
        blank=True,
        help_text=_(
            "Warning: everyone can read this address in the feed. Podcast apps send a code to it "
            "when you register the podcast. Leave it empty until an app asks for it."
        ),
    )
    podcast_castbox_url = models.URLField(_("podcast on Castbox"), blank=True)
    podcast_telegram_url = models.URLField(_("podcast on Telegram"), blank=True)
    podcast_apple_podcasts_url = models.URLField(_("podcast on Apple Podcasts"), blank=True)
    podcast_spotify_url = models.URLField(_("podcast on Spotify"), blank=True)

    show_podcast_on_home = models.BooleanField(
        _("show the podcast on the homepage"),
        default=True,
        help_text=_(
            "Only for the homepage. The podcast pages, the menu and the feed do not change."
        ),
    )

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
    def podcast_title(self):
        return self.podcast_name or gettext("Linguistics School")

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


class SlugMixin:
    """Make the address of an item from its English title or name. The model has a field `slug`."""

    SLUG_SOURCE = "title_en"

    @classmethod
    def slug_from(cls, text):
        max_length = cls._meta.get_field("slug").max_length
        return slugify(text or "")[:max_length].strip("-")

    def make_unique_slug(self):
        base = self.slug_from(getattr(self, self.SLUG_SOURCE))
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

    def clean(self):
        super().clean()
        source = getattr(self, self.SLUG_SOURCE)
        if source and not self.slug and not slugify(source):
            raise ValidationError(
                {self.SLUG_SOURCE: _("The English title or name needs Latin letters.")}
            )

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = self.make_unique_slug()
        super().save(*args, **kwargs)


class RenderedTextMixin:
    """For a model with a Markdown text that is rendered into calculated fields when it is saved.

    A subclass defines `render_texts(index)`, which fills the calculated fields.
    """

    MARKDOWN_FIELD = "body_md"
    CALCULATED_FIELDS = ()

    # Messages about the text, filled when it is rendered. The admin shows them.
    text_warnings = ()

    def save(self, *args, **kwargs):
        update_fields = kwargs.get("update_fields")
        if update_fields is None:
            self.render_texts()
        elif any(name.startswith(self.MARKDOWN_FIELD) for name in update_fields):
            self.render_texts()
            kwargs["update_fields"] = {*update_fields, *self.calculated_values()}
        super().save(*args, **kwargs)

    def render_markdown_field(self, index=None, current=None):
        """Render the text of every language. Return {language: result}, and keep the warnings."""
        # This module needs the models of this one.
        from .finder import SiteFinder

        finder, results = SiteFinder(current=current, index=index), {}
        for language, _name in settings.LANGUAGES:
            text = getattr(self, f"{self.MARKDOWN_FIELD}_{language}")
            results[language] = render_markdown(text, language, finder)
        warnings = [warning for result in results.values() for warning in result.warnings]
        self.text_warnings = list({str(warning): warning for warning in warnings}.values())
        return results

    def calculated_values(self):
        """Return the calculated fields as they are stored, with their column names."""
        columns = [
            f"{name}_{language}"
            for name in self.CALCULATED_FIELDS
            for language, _name in settings.LANGUAGES
        ]
        return {column: getattr(self, column) for column in columns}


class ContentModel(
    SlugMixin, RenderedTextMixin, TimeStampedModel, PublishableModel, EnglishVisibilityMixin
):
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

    objects = ContentQuerySet.as_manager()

    class Meta:
        abstract = True
        ordering = ["-published_at", "-created_at"]

    def __str__(self):
        return self.title

    def render_texts(self, index=None):
        """Fill the calculated fields of every language from its Markdown text."""
        for language, result in self.render_markdown_field(index, current=self).items():
            values = {"body_html": result.html} | {
                name: getattr(result, name) for name in self.CALCULATED_FIELDS[1:]
            }
            for name, value in values.items():
                setattr(self, f"{name}_{language}", value)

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


class Topic(SlugMixin, OrderedItem):
    """A subject such as phonetics. Every section of the site uses the same list."""

    SLUG_SOURCE = "name_en"
    required_texts = ("name",)

    name = models.CharField(_("name"), max_length=100)
    slug = models.SlugField(
        _("address"),
        max_length=100,
        unique=True,
        blank=True,
        help_text=_("Made from the English name. Better not to change it later."),
    )

    class Meta(OrderedItem.Meta):
        verbose_name = _("topic")
        verbose_name_plural = _("topics")


class Author(SlugMixin, models.Model):
    """A person whose name is on the texts. Authors have no account; Fateme enters them all."""

    SLUG_SOURCE = "name_en"

    name = models.CharField(_("first and last name"), max_length=150)
    role = models.CharField(
        _("short role"),
        max_length=150,
        blank=True,
        help_text=_("The line under the name, such as “Researcher and teacher”."),
    )
    field_and_degree = models.CharField(
        _("field of study and degree"),
        max_length=200,
        blank=True,
        help_text=_("In your own profile, this is also the second line about you on the homepage."),
    )
    workplace = models.CharField(_("university or workplace"), max_length=200, blank=True)
    bio = models.TextField(_("short introduction"), blank=True)
    photo = PreparedImageField(_("photo"), upload_to="authors", blank=True)
    slug = models.SlugField(
        _("address"),
        max_length=100,
        unique=True,
        blank=True,
        help_text=_("Made from the English name. Better not to change it later."),
    )
    email = models.EmailField(_("email"), blank=True)
    show_email = models.BooleanField(
        _("show the email on the site"),
        default=False,
        help_text=_("Check this only if the author agrees."),
    )
    telegram_url = models.URLField(_("Telegram link"), blank=True)
    instagram_url = models.URLField(_("Instagram link"), blank=True)
    linkedin_url = models.URLField(_("LinkedIn link"), blank=True)
    google_scholar_url = models.URLField(_("Google Scholar link"), blank=True)
    researchgate_url = models.URLField(_("ResearchGate link"), blank=True)

    # Fateme. A migration makes this row, and new texts get it as their author.
    is_default = models.BooleanField(editable=False, default=False)

    class Meta:
        verbose_name = _("author")
        verbose_name_plural = _("authors")
        ordering = ["-is_default", "name"]
        constraints = [
            models.UniqueConstraint(
                fields=["is_default"],
                condition=models.Q(is_default=True),
                name="core_only_one_default_author",
            ),
        ]

    def __str__(self):
        return self.name

    @classmethod
    def get_default(cls):
        return cls.objects.filter(is_default=True).first()

    @property
    def initial(self):
        """The first letter of the name, shown when there is no photo."""
        return self.name.strip()[:1]


class FAQItem(RenderedTextMixin, OrderedItem):
    """A question and its answer under any item of the site."""

    MARKDOWN_FIELD = "answer"
    CALCULATED_FIELDS = ("answer_html",)
    required_texts = ("question", "answer")

    content_type = models.ForeignKey(ContentType, on_delete=models.CASCADE)
    object_id = models.PositiveBigIntegerField()
    item = GenericForeignKey("content_type", "object_id")

    question = models.CharField(_("question"), max_length=300)
    answer = models.TextField(
        _("answer"), help_text=_("You can use Markdown here, as in the text of the item.")
    )
    answer_html = models.TextField(editable=False, blank=True)

    class Meta(OrderedItem.Meta):
        verbose_name = _("frequently asked question")
        verbose_name_plural = _("frequently asked questions")
        indexes = [models.Index(fields=["content_type", "object_id"])]

    def render_texts(self, index=None):
        for language, result in self.render_markdown_field(index).items():
            setattr(self, f"answer_html_{language}", result.html)


class FinishedTask(models.Model):
    """Remembers that a command ran, so that it never does its work a second time."""

    name = models.CharField(max_length=100, unique=True)
    finished_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        verbose_name = _("finished task")
        verbose_name_plural = _("finished tasks")

    def __str__(self):
        return self.name


class FormTry(models.Model):
    """One use of a public form, only to count them for an hour. See `core.limit`."""

    form = models.CharField(max_length=20)
    # A keyed code. The address itself is never stored.
    ip_hash = models.CharField(max_length=64)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        verbose_name = _("use of a form")
        verbose_name_plural = _("uses of forms")
        indexes = [models.Index(fields=["form", "ip_hash", "created_at"], name="core_form_limit")]

    def __str__(self):
        return self.form


def new_token():
    """Return a secret part for a link, which nobody can guess."""
    return secrets.token_urlsafe(32)


class Subscriber(models.Model):
    """An email address for the newsletter. Only a confirmed one gets it."""

    class Status(models.TextChoices):
        WAITING = "waiting", _("Not confirmed")
        CONFIRMED = "confirmed", _("Confirmed")
        UNSUBSCRIBED = "unsubscribed", _("Unsubscribed")

    # Always in small letters, so that one address cannot be here twice.
    email = models.EmailField(_("email"), unique=True)
    language = models.CharField(_("newsletter language"), max_length=2, choices=settings.LANGUAGES)
    status = models.CharField(
        _("status"), max_length=12, choices=Status.choices, default=Status.WAITING
    )
    created_at = models.DateTimeField(_("signed up at"), default=timezone.now, editable=False)
    confirmed_at = models.DateTimeField(_("confirmed at"), null=True, editable=False)
    unsubscribed_at = models.DateTimeField(_("unsubscribed at"), null=True, editable=False)
    # The last use of the form with this address, and the last email that it sent.
    requested_at = models.DateTimeField(default=timezone.now, editable=False)
    last_email_at = models.DateTimeField(null=True, editable=False)
    # Stored and not signed, so that old emails keep their links when the secret key changes.
    token = models.CharField(max_length=43, unique=True, default=new_token, editable=False)
    confirm_token = models.CharField(max_length=43, unique=True, null=True, editable=False)  # noqa: DJ001

    class Meta:
        verbose_name = _("newsletter subscriber")
        verbose_name_plural = _("newsletter subscribers")
        ordering = ["-created_at", "-pk"]

    def __str__(self):
        return self.email


class Newsletter(TimeStampedModel):
    """One newsletter. After "Send to all" nobody can change it."""

    class Status(models.TextChoices):
        DRAFT = "draft", _("Draft")
        QUEUED = "queued", _("Being sent")
        SENT = "sent", pgettext_lazy("newsletter", "Sent")

    language = models.CharField(
        _("language"),
        max_length=2,
        choices=settings.LANGUAGES,
        default="fa",
        help_text=_("Only the subscribers of this language get it."),
    )
    subject = models.CharField(_("email subject"), max_length=200)
    summary = models.CharField(
        _("short summary"),
        max_length=300,
        blank=True,
        help_text=_("One sentence under the title. You can leave it empty."),
    )
    body_md = models.TextField(
        _("text"),
        help_text=_(
            "You can use Markdown for paragraphs, headings, bold text, lists and links. "
            "Mail programs do not show pictures in the text, formulas and diagrams."
        ),
    )
    # Names and not classes, because the school uses the models of this file.
    lessons = models.ManyToManyField("school.Lesson", blank=True, verbose_name=_("lessons"))
    episodes = models.ManyToManyField(
        "school.Episode", blank=True, verbose_name=_("podcast episodes")
    )
    status = models.CharField(
        _("status"), max_length=10, choices=Status.choices, default=Status.DRAFT, editable=False
    )
    # The address of "view in browser". Nobody can guess it.
    public_id = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    queued_at = models.DateTimeField(_("sending started at"), null=True, editable=False)
    finished_at = models.DateTimeField(_("sending finished at"), null=True, editable=False)

    class Meta:
        verbose_name = _("newsletter")
        verbose_name_plural = _("newsletters")
        ordering = ["-created_at", "-pk"]

    def __str__(self):
        return self.subject


class Delivery(models.Model):
    """One newsletter for one subscriber. There is only one row, so nobody gets it twice."""

    class Status(models.TextChoices):
        WAITING = "waiting", _("Waiting")
        # Saved before the email leaves. After a crash, nobody knows if it did.
        SENDING = "sending", _("Leaving now")
        SENT = "sent", pgettext_lazy("email", "Sent")
        FAILED = "failed", _("Failed")
        UNCERTAIN = "uncertain", _("Not certain")
        SKIPPED = "skipped", _("Left out (unsubscribed)")

    newsletter = models.ForeignKey(Newsletter, on_delete=models.CASCADE, related_name="deliveries")
    # Empty after a subscriber is deleted. The numbers stay right without the address.
    subscriber = models.ForeignKey(
        Subscriber, on_delete=models.SET_NULL, null=True, related_name="deliveries"
    )
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.WAITING)
    tries = models.PositiveSmallIntegerField(default=0)
    # The last try. The hourly limit counts these.
    tried_at = models.DateTimeField(null=True, db_index=True)

    class Meta:
        verbose_name = _("sent email")
        verbose_name_plural = _("sent emails")
        constraints = [
            models.UniqueConstraint(
                fields=["newsletter", "subscriber"], name="core_one_email_for_each_subscriber"
            ),
        ]

    def __str__(self):
        return self.get_status_display()
