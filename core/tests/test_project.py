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
        "EMAIL_HOST": "mail.example.com",
        "DEFAULT_FROM_EMAIL": "website@example.com",
        "SITE_URL": "https://example.com",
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
        "EMAIL_HOST": "mail.example.com",
        "DEFAULT_FROM_EMAIL": "website@example.com",
        "SITE_URL": "https://example.com",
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


PRINT_EMAIL_SETTINGS = """
from django.conf import settings
print(settings.EMAIL_BACKEND.split(".")[-2], settings.EMAIL_TIMEOUT)
"""


def run_with_settings(name, code=PRINT_EMAIL_SETTINGS, **changes):
    """Run some code with these settings in a new process, whatever the real .env has."""
    empty = dict.fromkeys(["EMAIL_HOST", "DEFAULT_FROM_EMAIL", "EMAIL_HOST_USER"], "")
    env = {
        **os.environ,
        "DJANGO_SETTINGS_MODULE": f"config.settings.{name}",
        "DJANGO_SECRET_KEY": "only-for-this-test",
        "DJANGO_ALLOWED_HOSTS": "example.com",
        "EMAIL_USE_TLS": "off",
        "EMAIL_USE_SSL": "off",
        "SITE_URL": "https://example.com",
        **empty,
        **changes,
    }
    return subprocess.run(  # noqa: S603
        [sys.executable, "-c", f"import django\ndjango.setup()\n{code}"],
        cwd=settings.BASE_DIR,
        env=env,
        capture_output=True,
        text=True,
    )


@pytest.mark.parametrize("missing", ["EMAIL_HOST", "DEFAULT_FROM_EMAIL"])
@pytest.mark.parametrize("value", ["", "  "])
def test_production_stops_without_the_email_settings(missing, value):
    values = {"EMAIL_HOST": "mail.example.com", "DEFAULT_FROM_EMAIL": "website@example.com"}
    result = run_with_settings("prod", **values | {missing: value})
    assert result.returncode != 0
    assert f"ImproperlyConfigured: {missing} is missing. Production needs it" in result.stderr
    result = run_with_settings("prod", **values)
    assert result.stdout.split() == ["smtp", "5"], result.stderr


@pytest.mark.parametrize("value", ["", "http://example.com"])
def test_production_stops_without_its_own_secure_address(value):
    mail = {"EMAIL_HOST": "mail.example.com", "DEFAULT_FROM_EMAIL": "website@example.com"}
    result = run_with_settings("prod", SITE_URL=value, **mail)
    assert "ImproperlyConfigured: SITE_URL" in result.stderr


@pytest.mark.parametrize("value", ["example.com", "https://example.com/path"])
def test_address_of_the_site_must_be_only_a_domain(value):
    assert "SITE_URL must look like" in run_with_settings("dev", SITE_URL=value).stderr


def test_development_and_tests_start_without_a_mail_server():
    result = run_with_settings("dev")
    assert result.stdout.split() == ["console", "5"], result.stderr
    assert run_with_settings("test").returncode == 0
    assert run_with_settings("dev", EMAIL_HOST="127.0.0.1").stdout.split() == ["smtp", "5"]


def test_two_kinds_of_encryption_stop_the_site_with_a_clear_message():
    result = run_with_settings("dev", EMAIL_USE_TLS="on", EMAIL_USE_SSL="on")
    assert "Only one of EMAIL_USE_TLS and EMAIL_USE_SSL can be on." in result.stderr


def test_database_connection_gives_up_quickly():
    assert connection.get_connection_params()["connect_timeout"] <= 10


@pytest.mark.parametrize(
    ("name", "expected"), [("dev", []), ("prod", []), ("test", ["tests.testapp", "article"])]
)
def test_the_app_for_tests_is_never_in_the_real_site(name, expected):
    """Its section in the menu of the panel exists only while the tests run."""
    code = """
from django.apps import apps
from django.contrib import admin
import config.urls
print(*[app.name for app in apps.get_app_configs() if app.name.startswith("tests")])
print(*[model._meta.model_name for model in admin.site._registry
        if model.__module__.startswith("tests")])
"""
    mail = {"EMAIL_HOST": "mail.example.com", "DEFAULT_FROM_EMAIL": "website@example.com"}
    result = run_with_settings(name, code, **mail)
    assert result.returncode == 0, result.stderr
    assert result.stdout.split() == expected
