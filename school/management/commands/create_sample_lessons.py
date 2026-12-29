from django.core.management.base import BaseCommand
from django.db import transaction

from core.models import FinishedTask
from school.samples import FOLDER, SAMPLE_LESSONS, create_lesson, create_sample_image


class Command(BaseCommand):
    help = (
        "Create the two sample lessons as drafts. It works only once: after that the lessons "
        "belong to Fateme, and running it again never changes them or brings them back."
    )

    @transaction.atomic
    def handle(self, *args, **options):
        _task, is_new = FinishedTask.objects.get_or_create(name="create_sample_lessons")
        if not is_new:
            self.stdout.write("The sample lessons were already created once. Nothing was changed.")
            return
        create_sample_image()
        for slug in SAMPLE_LESSONS:
            lesson = create_lesson(FOLDER, slug)
            result = "created as a draft" if lesson else "skipped, this address is already used"
            self.stdout.write(f"{slug}: {result}")
