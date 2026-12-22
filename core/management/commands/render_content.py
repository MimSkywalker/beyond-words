from django.core.management.base import BaseCommand, CommandError

from core.rerender import rerender_content


class Command(BaseCommand):
    help = "Render every text again, to update its links, images and calculated values."

    def handle(self, *args, **options):
        result = rerender_content()
        self.stdout.write(f"Checked {result.checked} items and changed {result.changed}.")
        if result.failed:
            raise CommandError(
                f"{len(result.failed)} items failed; the log has the details: "
                + ", ".join(result.failed)
            )
