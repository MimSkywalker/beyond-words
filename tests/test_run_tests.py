"""The script that runs the tests in parallel parts. None of these tests starts a real part."""

import signal
import subprocess
import sys
import time

import psycopg
import pytest
from django.conf import settings
from psycopg import sql

from scripts import run_tests


def python(code):
    return [sys.executable, "-c", code]


def test_every_browser_file_is_in_exactly_one_part():
    files = run_tests.find_browser_files()
    folder = settings.BASE_DIR / "tests/e2e"
    assert set(files) == set(folder.glob("test_*.py"))

    commands = run_tests.make_commands(files)
    assert commands.pop("fast")[-2:] == ["-m", "not e2e"]
    assert len(commands) == run_tests.BROWSER_PARTS
    assert all("e2e" in command for command in commands.values())
    in_parts = [name for command in commands.values() for name in command if name.endswith(".py")]
    assert sorted(in_parts) == sorted(map(str, files))


def test_files_that_cannot_be_collected_stop_the_script(monkeypatch):
    monkeypatch.setattr(run_tests, "PYTEST", python("print('broken file'); exit(2)"))
    with pytest.raises(run_tests.CollectionFailed, match="broken file"):
        run_tests.find_browser_files()


def test_each_part_has_its_own_database_and_exit_code(tmp_path, capsys):
    show_name = "import os, sys; print(os.environ['DB_NAME'], sys.argv[1])"
    commands = {"good": python(show_name), "bad": python(f"{show_name}; exit(3)")}
    assert run_tests.run_parts(commands, "site", tmp_path) == {"good": 0, "bad": 3}
    output = (tmp_path / "good.txt").read_text()
    assert output == f"site_parallel_good --output={tmp_path / 'good'}\n"
    output = (tmp_path / "bad.txt").read_text()
    assert output == f"site_parallel_bad --output={tmp_path / 'bad'}\n"
    output = capsys.readouterr().out
    assert "good: passed" in output
    assert "bad: FAILED (3)" in output


@pytest.fixture
def run_with(monkeypatch, tmp_path):
    """Run the whole script with other commands, and record the databases it deletes."""
    dropped = []
    monkeypatch.setattr(run_tests, "LOGS", tmp_path)
    monkeypatch.setattr(run_tests, "find_browser_files", lambda: [])
    monkeypatch.setattr(run_tests, "drop_test_databases", lambda _, parts: dropped.extend(parts))
    monkeypatch.setenv("DJANGO_SETTINGS_MODULE", "config.settings.test")
    monkeypatch.setattr(sys, "path", [*sys.path])

    def run(commands):
        monkeypatch.setattr(run_tests, "make_commands", lambda files: commands)
        return run_tests.run(), dropped

    return run


@pytest.mark.parametrize(("code", "expected"), [(0, 0), (1, 1), (5, 1)])
def test_one_failed_part_fails_the_run_and_the_databases_are_deleted(run_with, code, expected):
    commands = {"one": python("pass"), "two": python(f"exit({code})")}
    assert run_with(commands) == (expected, ["one", "two"])


def test_interrupted_run_deletes_the_databases(run_with, monkeypatch):
    def interrupt(*args):
        raise KeyboardInterrupt

    monkeypatch.setattr(run_tests, "report", interrupt)
    assert run_with({"one": python("pass")}) == (run_tests.INTERRUPTED, ["one"])


def test_parts_that_ignore_the_interrupt_are_ended(monkeypatch):
    monkeypatch.setattr(run_tests, "STOP_SECONDS", 0.2)
    code = "import signal, time; signal.signal(signal.SIGINT, signal.SIG_IGN); print(flush=True)"
    process = subprocess.Popen(  # noqa: S603
        python(f"{code}; time.sleep(60)"), stdout=subprocess.PIPE, start_new_session=True
    )
    with process:
        process.stdout.readline()  # From here on, it ignores the interrupt.
        start = time.monotonic()
        run_tests.stop([process])
        assert process.returncode == -signal.SIGKILL
        assert time.monotonic() - start < 10


def test_only_the_databases_of_the_parts_are_deleted():
    database = settings.DATABASES["default"]
    options = {
        "host": database["HOST"],
        "port": database["PORT"],
        "user": database["USER"],
        "password": database["PASSWORD"],
        "dbname": "postgres",
    }
    names = [f"test_{run_tests.database_name(database['NAME'], part)}" for part in ["x1", "x2"]]
    find = "SELECT datname FROM pg_database WHERE datname = ANY(%s)"
    with psycopg.connect(**options, autocommit=True) as connection:
        try:
            for name in names:
                connection.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
            # An open connection, as of a part that was ended, does not stop it.
            with psycopg.connect(**{**options, "dbname": names[0]}):
                run_tests.drop_test_databases(database, ["x1", "missing"])
            assert connection.execute(find, [names]).fetchall() == [(names[1],)]
        finally:
            run_tests.drop_test_databases(database, ["x1", "x2"])
        assert connection.execute(find, [names]).fetchall() == []
