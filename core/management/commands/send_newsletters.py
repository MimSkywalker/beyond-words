from django.core.management.base import BaseCommand

from core.limit import delete_old_tries
from core.newsletter.sending import send_waiting
from core.newsletter.subscribers import delete_unconfirmed


class Command(BaseCommand):
    help = "Send the next emails of the newsletters in the queue. Run it every few minutes."

    def handle(self, *args, **options):
        delete_old_tries()
        deleted = delete_unconfirmed()
        if deleted:
            self.stdout.write(f"Addresses deleted, never confirmed: {deleted}")
        result = send_waiting()
        if result.is_busy:
            self.stdout.write("Another run is working now. Nothing was sent.")
            return
        for status, count in result.counts.items():
            if count:
                self.stdout.write(f"{status.value}: {count}")
        if result.stopped:
            self.stdout.write(f"Stopped early. {result.stopped}")
