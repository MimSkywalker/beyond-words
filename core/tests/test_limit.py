"""The limit of a public form. The lock is tested with the contact form."""

from datetime import timedelta

import pytest
from django.utils import timezone

from core.client_ip import hash_ip, parse_ip
from core.limit import allow_try, delete_old_tries
from core.models import FormTry

pytestmark = pytest.mark.django_db

FIRST, SECOND = [hash_ip(parse_ip(address)) for address in ["192.0.2.1", "192.0.2.2"]]


def test_each_visitor_and_each_form_is_counted_alone():
    assert [allow_try("a", FIRST, 2) for _ in range(3)] == [True, True, False]
    assert allow_try("a", SECOND, 2)
    assert allow_try("b", FIRST, 2)
    # A refused try is not counted, so waiting an hour is always enough.
    assert FormTry.objects.filter(form="a", ip_hash=FIRST).count() == 2


def test_a_try_counts_for_an_hour_and_is_then_deleted():
    allow_try("a", FIRST, 1)
    FormTry.objects.update(created_at=timezone.now() - timedelta(minutes=59))
    delete_old_tries()
    assert not allow_try("a", FIRST, 1)
    FormTry.objects.update(created_at=timezone.now() - timedelta(minutes=61))
    assert allow_try("a", FIRST, 1)
    delete_old_tries()
    assert FormTry.objects.count() == 1


def test_without_an_address_there_is_no_limit_but_a_warning(caplog):
    assert all(allow_try("a", "", 1) for _ in range(3))
    assert "no visitor address" in caplog.text
    assert not FormTry.objects.exists()
