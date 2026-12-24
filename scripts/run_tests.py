"""Run all tests in parts that run at the same time, each with its own test database.

    .venv/bin/python scripts/run_tests.py

The parts together are every test, also of files that are added later. The output of each part is
in `test-results/parallel/`. The exit code is 0 only if every part passed.
"""

import fcntl
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import psycopg
from psycopg import sql

BASE_DIR = Path(__file__).resolve().parent.parent
LOGS = BASE_DIR / "test-results/parallel"
BROWSER_PARTS = 4
# How long an interrupted part gets to delete its own database and close its browser.
STOP_SECONDS = 15
INTERRUPTED = 130

# The parts would overwrite each other's cache.
PYTEST = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"]


class CollectionFailed(Exception):
    """Pytest could not make the list of the browser tests."""


def find_browser_files():
    """Ask pytest which files have browser tests, so that no file can be forgotten."""
    result = subprocess.run(  # noqa: S603
        [*PYTEST, "-m", "e2e", "--collect-only"], cwd=BASE_DIR, capture_output=True, text=True
    )
    if result.returncode != 0:
        raise CollectionFailed(result.stdout + result.stderr)
    names = {line.split("::")[0] for line in result.stdout.splitlines() if ".py::" in line}
    return [BASE_DIR / name for name in names]


def split_files(files, number):
    """Divide the files into groups of about the same size. A longer file takes longer to run."""
    groups = [[] for _ in range(number)]
    sizes = [0] * number
    for file in sorted(files, key=lambda file: (-file.stat().st_size, file)):
        smallest = sizes.index(min(sizes))
        groups[smallest].append(file)
        sizes[smallest] += file.stat().st_size
    return [group for group in groups if group]


def make_commands(browser_files):
    commands = {"fast": [*PYTEST, "-m", "not e2e"]}
    for number, files in enumerate(split_files(browser_files, BROWSER_PARTS), start=1):
        commands[f"browser{number}"] = [*PYTEST, "-m", "e2e", *map(str, files)]
    return commands


def database_name(base, part):
    """Return the DB_NAME of a part. The tests put "test_" before it."""
    return f"{base}_parallel_{part}"


def drop_test_databases(database, parts):
    """Delete what a failed or interrupted part left behind. Only the names of this script."""
    with psycopg.connect(
        host=database["HOST"],
        port=database["PORT"],
        user=database["USER"],
        password=database["PASSWORD"],
        dbname="postgres",
        connect_timeout=5,
        autocommit=True,
    ) as connection:
        # Without this, every database that is already gone gives a notice.
        connection.execute("SET client_min_messages = warning")
        for part in parts:
            name = sql.Identifier(f"test_{database_name(database['NAME'], part)}")
            connection.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(name))


def stop(processes):
    """Let the parts end by themselves, then end them together with their browsers."""
    for process in processes:
        if process.poll() is None:
            process.send_signal(signal.SIGINT)
    deadline = time.monotonic() + STOP_SECONDS
    try:
        for process in processes:
            process.wait(max(0, deadline - time.monotonic()))
    except (subprocess.TimeoutExpired, KeyboardInterrupt):
        print("Some parts did not stop, so they are ended now.")
    finally:
        for process in processes:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass  # Nothing of this part is still running.
            process.wait()


def run_parts(commands, base_name, logs):
    """Run every command at the same time and return the exit code of each part."""
    logs.mkdir(parents=True, exist_ok=True)
    start = time.monotonic()
    processes, codes = {}, {}
    try:
        for part, command in commands.items():
            env = {**os.environ, "DB_NAME": database_name(base_name, part)}
            with (logs / f"{part}.txt").open("wb") as log:
                # Playwright empties its output folder first, so no part can use the shared one.
                # In a session of its own, Ctrl+C reaches only this script, which then
                # stops the parts in order.
                processes[part] = subprocess.Popen(  # noqa: S603
                    [*command, f"--output={logs / part}"],
                    cwd=BASE_DIR,
                    env=env,
                    stdin=subprocess.DEVNULL,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    start_new_session=True,
                )
        while len(codes) < len(processes):
            for part, process in processes.items():
                if part not in codes and process.poll() is not None:
                    codes[part] = process.returncode
                    report(part, process.returncode, logs, time.monotonic() - start)
            time.sleep(0.1)
    finally:
        stop(list(processes.values()))
    return codes


def report(part, code, logs, seconds):
    output = (logs / f"{part}.txt").read_text(encoding="utf-8", errors="replace").strip()
    if code != 0:
        print(output)
    summary = output.splitlines()[-1] if output else "no output"
    print(f"{part}: {'passed' if code == 0 else f'FAILED ({code})'}, {seconds:.0f}s: {summary}")


def interrupt(signal_number, frame):
    raise KeyboardInterrupt


def main():
    # The same steps as for Ctrl+C when the script is ended or its terminal is closed.
    signal.signal(signal.SIGTERM, interrupt)
    signal.signal(signal.SIGHUP, interrupt)
    sys.stdout.reconfigure(line_buffering=True)

    # The lock ends together with this process, however it ends.
    with Path(__file__).open() as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            print("This script is already running. Two runs would share their databases.")
            return 1
        return run()


def run():
    sys.path.insert(0, str(BASE_DIR))
    os.environ["DJANGO_SETTINGS_MODULE"] = "config.settings.test"
    from django.conf import settings

    database = settings.DATABASES["default"]
    commands = {}
    try:
        commands = make_commands(find_browser_files())
        codes = run_parts(commands, database["NAME"], LOGS)
    except CollectionFailed as error:
        print(error)
        return 1
    except KeyboardInterrupt:
        print("Interrupted.")
        return INTERRUPTED
    finally:
        drop_test_databases(database, commands)

    failed = [part for part, code in codes.items() if code != 0]
    print(f"Failed parts: {', '.join(failed)}" if failed else "Every part passed.")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
