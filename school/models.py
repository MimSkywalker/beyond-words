import uuid
from datetime import timedelta

from django.contrib.contenttypes.fields import GenericRelation
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator, URLValidator
from django.db import models, transaction
from django.db.models.signals import post_delete
from django.dispatch import receiver
from django.urls import reverse
from django.utils.translation import gettext
from django.utils.translation import gettext_lazy as _

from core.fields import PreparedImageField
from core.formatting import format_digits
from core.models import Author, ContentModel, FAQItem, OrderedItem, Topic
from core.validators import validate_attachment, validate_episode_logo
from core.wikilinks import register_wikilinks

# DJ008 below: the base classes define `__str__`, but Ruff does not look into other files.


@register_wikilinks("school")
class Lesson(ContentModel):
    topic = models.ForeignKey(
        Topic, on_delete=models.PROTECT, related_name="lessons", verbose_name=_("topic")
    )
    author = models.ForeignKey(
        Author, on_delete=models.PROTECT, related_name="lessons", verbose_name=_("author")
    )
    questions = GenericRelation(FAQItem)

    class Meta(ContentModel.Meta):
        verbose_name = _("lesson")
        verbose_name_plural = _("lessons")

    def save(self, *args, **kwargs):
        if self.author_id is None:
            self.author = Author.get_default()
        super().save(*args, **kwargs)

    def get_absolute_url(self):
        return reverse("school:lesson", args=[self.slug])


class LessonAttachment(OrderedItem):  # noqa: DJ008
    """A PDF file to download under a lesson."""

    required_texts = ("title",)

    lesson = models.ForeignKey(Lesson, on_delete=models.CASCADE, related_name="attachments")
    title = models.CharField(_("title"), max_length=200)
    file = models.FileField(
        _("PDF file"),
        upload_to="lessons",
        validators=[validate_attachment],
        help_text=_("Only PDF, up to 20 megabytes."),
    )
    # Stored, so that a page does not ask the file storage for it.
    size = models.PositiveIntegerField(editable=False, default=0)

    class Meta(OrderedItem.Meta):
        verbose_name = _("file to download")
        verbose_name_plural = _("files to download")

    def save(self, *args, **kwargs):
        if not self.file._committed:
            self.size = self.file.size
        with transaction.atomic():
            old = type(self).objects.filter(pk=self.pk).values_list("file", flat=True).first()
            super().save(*args, **kwargs)
            if old and old != self.file.name:
                delete_file_after_commit(old)


def delete_file_after_commit(name):
    """Delete a file that no attachment uses any more, unless the change is rolled back."""

    def run():
        if not LessonAttachment.objects.filter(file=name).exists():
            LessonAttachment._meta.get_field("file").storage.delete(name)

    # "robust" means that a problem with the old file cannot break the finished change.
    transaction.on_commit(run, robust=True)


@receiver(post_delete, sender=LessonAttachment)
def delete_file_of_deleted_attachment(instance, **kwargs):
    if instance.file:
        delete_file_after_commit(instance.file.name)


@register_wikilinks("school")
class Episode(ContentModel):
    """An episode of the podcast. Its MP3 file is on another site, and only the link is here."""

    # A draft can miss these. The player and the feed need all of them.
    AUDIO_FIELDS = ["audio_url", "duration", "file_size"]

    # The name of the episode in the feed. Podcast apps show an episode again as a new one when it
    # changes, so nothing may change it: not the address, not the domain, and not the audio file.
    guid = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    number = models.PositiveIntegerField(
        _("episode number"), unique=True, validators=[MinValueValidator(1)]
    )
    audio_url = models.URLField(
        _("link of the audio file"),
        max_length=500,
        blank=True,
        validators=[URLValidator(schemes=["http", "https"])],
        help_text=_("The direct link of the MP3 file. It usually ends with .mp3."),
    )
    duration = models.DurationField(
        _("duration"),
        null=True,
        blank=True,
        help_text=_('Hours, minutes and seconds, such as <span dir="ltr">0:24:10</span>.'),
    )
    file_size = models.PositiveBigIntegerField(
        _("file size (bytes)"),
        null=True,
        blank=True,
        validators=[MinValueValidator(1)],
        help_text=_("Podcast apps need the exact size. The button above can read it."),
    )
    # Only decides which episodes are related.
    topic = models.ForeignKey(
        Topic,
        on_delete=models.PROTECT,
        related_name="episodes",
        verbose_name=_("topic"),
        null=True,
        blank=True,
    )
    cover = PreparedImageField(
        _("episode logo"),
        upload_to="episodes",
        blank=True,
        width_field="cover_side",
        validators=[validate_episode_logo],
        help_text=_(
            "A square JPG or PNG image, best from 1400 to 3000 pixels on each side. "
            "If it is empty, the podcast cover is shown."
        ),
    )
    # Stored, so that the feed does not open every image. It comes after the image, see MediaImage.
    cover_side = models.PositiveIntegerField(editable=False, null=True)
    castbox_url = models.URLField(_("episode on Castbox"), blank=True)
    telegram_url = models.URLField(_("episode on Telegram"), blank=True)
    apple_podcasts_url = models.URLField(_("episode on Apple Podcasts"), blank=True)
    spotify_url = models.URLField(_("episode on Spotify"), blank=True)
    questions = GenericRelation(FAQItem)

    class Meta(ContentModel.Meta):
        verbose_name = _("podcast episode")
        verbose_name_plural = _("podcast episodes")
        constraints = [
            models.CheckConstraint(
                condition=models.Q(status="draft")
                | (
                    ~models.Q(audio_url="")
                    & models.Q(duration__isnull=False, file_size__isnull=False)
                ),
                name="school_published_episode_has_audio",
                violation_error_message=_("A published episode needs its audio file."),
            ),
        ]

    def clean(self):
        super().clean()
        errors = {}
        if self.duration is not None and self.duration < timedelta(seconds=1):
            errors["duration"] = _("The duration must be at least one second.")
        if self.status == self.Status.PUBLISHED:
            for name in self.AUDIO_FIELDS:
                if getattr(self, name) in (None, ""):
                    errors[name] = _("Fill this in before publishing the episode.")
        if errors:
            raise ValidationError(errors)

    def get_absolute_url(self):
        return reverse("school:episode", args=[self.slug])

    @property
    def label(self):
        return gettext("Episode %(number)s") % {"number": format_digits(self.number)}

    @classmethod
    def next_number(cls):
        return (cls.objects.aggregate(last=models.Max("number"))["last"] or 0) + 1
