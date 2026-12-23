"""``create_demo_accounts``."""

from io import StringIO

import pytest
from django.core.management import CommandError, call_command

from apps.accounts.models import Role, User

pytestmark = pytest.mark.django_db

PASSWORD = "SmartStock-Demo-2026"


def test_creates_both_accounts_and_prints_the_login(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DEMO_PASSWORD", PASSWORD)
    out = StringIO()

    call_command("create_demo_accounts", stdout=out)

    admin = User.objects.get(email="admin@smartstock.mr")
    manager = User.objects.get(email="gestionnaire@smartstock.mr")
    assert admin.role == Role.ADMIN
    assert manager.role == Role.MANAGER
    assert admin.check_password(PASSWORD)
    assert manager.check_password(PASSWORD)
    assert "admin@smartstock.mr" in out.getvalue()
    assert "gestionnaire@smartstock.mr" in out.getvalue()
    assert PASSWORD in out.getvalue()


def test_is_idempotent_and_resets_the_accounts(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DEMO_PASSWORD", PASSWORD)
    call_command("create_demo_accounts", stdout=StringIO())
    User.objects.filter(email="gestionnaire@smartstock.mr").update(is_active=False, role="ADMIN")

    call_command("create_demo_accounts", "--password", "Autre-secret-2027", stdout=StringIO())

    manager = User.objects.get(email="gestionnaire@smartstock.mr")
    assert User.objects.count() == 2
    assert manager.is_active
    assert manager.role == Role.MANAGER
    assert manager.check_password("Autre-secret-2027")


def test_requires_a_strong_password(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DEMO_PASSWORD", raising=False)
    with pytest.raises(CommandError, match="DEMO_PASSWORD"):
        call_command("create_demo_accounts", stdout=StringIO())
    with pytest.raises(CommandError):
        call_command("create_demo_accounts", "--password", "court", stdout=StringIO())
