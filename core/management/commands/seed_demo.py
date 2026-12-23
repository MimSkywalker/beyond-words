from importlib import import_module

from django.apps import apps
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils.module_loading import module_has_submodule

# Apps are filled in this order and emptied in the reverse order.
DEMO_APPS = ["core", "resume", "contact", "school", "publications", "journal"]


def get_demo_module(label):
    """Return the app's `demo` module, or None if the app has no demo data yet.

    The module must define `seed()`, which is safe to run many times,
    and `reset()`, which deletes only what `seed()` creates.
    `seed()` can return a short note, which is shown instead of "done".
    """
    app_module = apps.get_app_config(label).module
    if not module_has_submodule(app_module, "demo"):
        return None
    return import_module(f"{app_module.__name__}.demo")


class Command(BaseCommand):
    help = "Fill the database with demo content. Refuses to run on the live site."

    def add_arguments(self, parser):
        parser.add_argument("--only", choices=DEMO_APPS, help="Use the demo data of one app only.")
        parser.add_argument(
            "--reset", action="store_true", help="Delete the demo data, then create it again."
        )
        parser.add_argument(
            "--allow-staging",
            action="store_true",
            help="Allow running with DEBUG=False. Never use this on the live site.",
        )

    def handle(self, *args, only, reset, allow_staging, **options):
        # This guard must stay first: nothing may touch the database before it.
        if not settings.DEBUG and not allow_staging:
            raise CommandError(
                "DEBUG is off, so this may be the live site. Nothing was changed. "
                "On a staging site, add --allow-staging."
            )

        labels = [only] if only else DEMO_APPS
        modules = {label: get_demo_module(label) for label in labels}

        # All or nothing: an error leaves the database as it was.
        with transaction.atomic():
            if reset:
                for label in reversed(labels):
                    if modules[label]:
                        modules[label].reset()
            notes = {label: modules[label].seed() for label in labels if modules[label]}

        for label in labels:
            result = (notes[label] or "done") if modules[label] else "no demo data yet"
            self.stdout.write(f"{label}: {result}")
