import os
import re
import subprocess
import sys

import pytest
from django.apps import apps
from django.conf import settings
from django.core.management import call_command
from django.db import connection
from django.utils import translation

SITE_APPS = ["core", "resume", "contact", "school", "publications", "journal"]


@pytest.mark.parametrize("label", SITE_APPS)
def test_site_app_is_installed_with_persian_name(label):
    with translation.override("fa"):
        verbose_name = str(apps.get_app_config(label).verbose_name)
    assert re.search(r"[\u0600-\u06FF]", verbose_name)
    assert not re.search(r"[A-Za-z]", verbose_name)


@pytest.mark.django_db
def test_database_is_postgresql():
    assert connection.vendor == "postgresql"
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
        assert cursor.fetchone() == (1,)


@pytest.mark.django_db
def test_no_missing_migrations():
    call_command("makemigrations", check=True, dry_run=True)


def test_production_settings_pass_the_deploy_check():
    # A separate process, because the settings of this one are already loaded.
    env = {
        **os.environ,
        "DJANGO_SETTINGS_MODULE": "config.settings.prod",
        "DJANGO_SECRET_KEY": "0123456789-abcdefghijklmnopqrstuvwxyz-only-for-this-test",
        "DJANGO_ALLOWED_HOSTS": "example.com",
    }
    # Only the browser tests need this variable; it must never reach production.
    env.pop("DJANGO_ALLOW_ASYNC_UNSAFE", None)
    result = subprocess.run(
        [sys.executable, "manage.py", "check", "--deploy"],
        cwd=settings.BASE_DIR,
        env=env,
        capture_output=True,
        text=True,
    )
    output = result.stdout + result.stderr
    assert result.returncode == 0, output
    # HSTS (W004) stays off until the site has its final domain and HTTPS.
    assert set(re.findall(r"\(([a-z_]+\.[EWC]\d+)\)", output)) == {"security.W004"}, output


def test_styleguide_does_not_exist_in_production():
    env = {
        **os.environ,
        "DJANGO_SETTINGS_MODULE": "config.settings.prod",
        "DJANGO_SECRET_KEY": "only-for-this-test",
        "DJANGO_ALLOWED_HOSTS": "example.com",
    }
    env.pop("DJANGO_ALLOW_ASYNC_UNSAFE", None)
    code = """
import django
django.setup()
from django.urls import Resolver404, resolve
print(resolve("/fa/").view_name)
for language in ["fa", "en"]:
    try:
        resolve(f"/{language}/dev/styleguide/")
    except Resolver404:
        print("missing")
"""
    result = subprocess.run(  # noqa: S603
        [sys.executable, "-c", code],
        cwd=settings.BASE_DIR,
        env=env,
        capture_output=True,
        text=True,
    )
    assert result.stdout.split() == ["core:home", "missing", "missing"], result.stderr


def test_unknown_media_storage_stops_the_site_with_a_clear_message():
    env = {**os.environ, "MEDIA_STORAGE": "cloud"}
    result = subprocess.run(
        [sys.executable, "manage.py", "check"],
        cwd=settings.BASE_DIR,
        env=env,
        capture_output=True,
        text=True,
    )
    assert result.returncode != 0
    assert "MEDIA_STORAGE is 'cloud', but it must be one of: local." in result.stderr


def test_database_connection_gives_up_quickly():
    assert connection.get_connection_params()["connect_timeout"] <= 10
