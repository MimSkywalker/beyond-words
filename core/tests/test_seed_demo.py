from types import SimpleNamespace

import pytest
from django.core.management import CommandError, call_command

from core.management.commands import seed_demo


@pytest.fixture
def calls(monkeypatch):
    """Give every app a fake demo module and record what the command runs."""
    log = []

    def fake_module(label):
        return SimpleNamespace(
            seed=lambda: log.append(f"seed {label}"),
            reset=lambda: log.append(f"reset {label}"),
        )

    monkeypatch.setattr(seed_demo, "get_demo_module", fake_module)
    return log


@pytest.mark.parametrize("args", [[], ["--reset"], ["--only=core"], ["--only=core", "--reset"]])
def test_refuses_to_run_when_debug_is_off(settings, calls, args):
    # No database access is allowed in this test, so it also proves the guard comes first.
    settings.DEBUG = False
    with pytest.raises(CommandError, match="--allow-staging"):
        call_command("seed_demo", *args)
    assert calls == []


@pytest.mark.django_db
def test_allow_staging_lets_it_run_when_debug_is_off(settings, calls):
    settings.DEBUG = False
    call_command("seed_demo", "--only=core", "--reset", "--allow-staging")
    assert calls == ["reset core", "seed core"]


@pytest.mark.django_db
def test_seeds_every_app_without_deleting(settings, calls):
    settings.DEBUG = True
    call_command("seed_demo")
    assert calls == [f"seed {label}" for label in seed_demo.DEMO_APPS]


@pytest.mark.django_db
def test_reset_deletes_everything_in_reverse_order_before_seeding(settings, calls):
    settings.DEBUG = True
    call_command("seed_demo", "--reset")
    assert calls == [f"reset {label}" for label in reversed(seed_demo.DEMO_APPS)] + [
        f"seed {label}" for label in seed_demo.DEMO_APPS
    ]


@pytest.mark.django_db
def test_only_runs_one_app(settings, calls):
    settings.DEBUG = True
    call_command("seed_demo", "--only=journal")
    assert calls == ["seed journal"]


def test_unknown_app_is_rejected(settings, calls):
    settings.DEBUG = True
    with pytest.raises(CommandError, match="invalid choice"):
        call_command("seed_demo", "--only=unknown")
    assert calls == []


def test_demo_module_is_found_only_when_the_app_has_one(monkeypatch):
    demo = SimpleNamespace()
    monkeypatch.setattr(seed_demo, "module_has_submodule", lambda module, name: False)
    assert seed_demo.get_demo_module("core") is None

    monkeypatch.setattr(seed_demo, "module_has_submodule", lambda module, name: name == "demo")
    monkeypatch.setattr(seed_demo, "import_module", {"core.demo": demo}.__getitem__)
    assert seed_demo.get_demo_module("core") is demo
