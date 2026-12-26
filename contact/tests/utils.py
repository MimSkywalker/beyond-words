from importlib import import_module

from django.apps import apps

from contact.models import Service

migration = import_module("contact.migrations.0002_default_services")


def restore_default_services():
    """Put the default services back.

    The browser tests and other tests with real transactions empty all tables,
    so a test that needs these services must not rely on the migration.
    """
    Service.objects.all().delete()
    migration.create_services(apps, None)
