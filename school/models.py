from django.contrib.contenttypes.fields import GenericRelation
from django.db import models, transaction
from django.db.models.signals import post_delete
from django.dispatch import receiver
from django.urls import reverse
from django.utils.translation import gettext_lazy as _

from core.models import Author, ContentModel, FAQItem, OrderedItem, Topic
from core.validators import validate_attachment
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
