import gettext
import os
import re
import shutil
import subprocess
import sys

import pytest
from django.conf import settings

SITE_APPS = ["core", "resume", "contact", "school", "publications", "journal"]
PO_FILE = settings.BASE_DIR / "locale/fa/LC_MESSAGES/django.po"
# What the real site starts with: the name of Fateme and the services. `seed_demo` never runs there.
PERSIAN_DATA = [
    "core/migrations/0006_default_author.py",
    "contact/migrations/0002_default_services.py",
]
PERSIAN = re.compile(r"[\u0600-\u06FF]")

needs_gettext = pytest.mark.skipif(not shutil.which("msgfmt"), reason="gettext is not installed")


def test_application_code_and_templates_have_no_persian_text():
    files = [settings.BASE_DIR / "manage.py", *(settings.BASE_DIR / "templates").rglob("*.*")]
    for folder in ["config", *SITE_APPS]:
        files += [
            path
            for path in (settings.BASE_DIR / folder).rglob("*.py")
            if "tests" not in path.parts and path.name != "demo.py"
        ]
    assert len(files) > 20
    with_persian = [
        str(path.relative_to(settings.BASE_DIR))
        for path in files
        if PERSIAN.search(path.read_text(encoding="utf-8"))
    ]
    assert with_persian == PERSIAN_DATA


@needs_gettext
def test_every_source_string_has_a_persian_translation(tmp_path):
    # Collect the strings again in a copy, so the test never changes the project.
    ignore = shutil.ignore_patterns("tests", "__pycache__")
    for folder in ["config", *SITE_APPS, "templates", "locale"]:
        shutil.copytree(settings.BASE_DIR / folder, tmp_path / folder, ignore=ignore)
    env = {key: value for key, value in os.environ.items() if key != "DJANGO_SETTINGS_MODULE"}
    subprocess.run(
        [sys.executable, "-m", "django", "makemessages", "-l", "fa"],
        cwd=tmp_path,
        env=env,
        check=True,
        capture_output=True,
    )
    result = subprocess.run(  # noqa: S603
        [shutil.which("msgfmt"), "--check", "--statistics", "-o", os.devnull, "django.po"],
        cwd=tmp_path / "locale/fa/LC_MESSAGES",
        env={**env, "LC_ALL": "C"},
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr
    # Fuzzy or missing translations would be listed after the first number.
    assert re.fullmatch(r"\d+ translated messages?\.", result.stderr.strip()), result.stderr


@needs_gettext
def test_compiled_translations_are_up_to_date(tmp_path):
    fresh = tmp_path / "django.mo"
    subprocess.run([shutil.which("msgfmt"), "-o", fresh, PO_FILE], check=True)  # noqa: S603

    def read(path):
        with path.open("rb") as file:
            return gettext.GNUTranslations(file)._catalog

    assert read(PO_FILE.with_suffix(".mo")) == read(fresh)
