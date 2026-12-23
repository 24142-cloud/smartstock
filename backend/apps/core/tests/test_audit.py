"""Audit log: append-only at the database level, written by ``record_audit``."""

from collections.abc import Callable
from typing import Any

import pytest
from django.db import DatabaseError, transaction
from rest_framework.request import Request
from rest_framework.test import APIRequestFactory

from apps.accounts import services as accounts
from apps.accounts.models import Role, User
from apps.accounts.tests.factories import UserFactory
from apps.core import services as core
from apps.core.models import AuditAction, AuditLog, SystemSettings
from apps.core.services import diff, record_audit

pytestmark = pytest.mark.django_db


def test_record_audit_stores_the_target(admin_user: User) -> None:
    entry = record_audit(
        actor=admin_user, action=AuditAction.UPDATE, target=admin_user, changes={"a": [1, 2]}
    )

    assert entry.target_type == "accounts.user"
    assert entry.target_id == admin_user.pk
    assert entry.target_repr == str(admin_user)
    assert entry.ip is None
    assert str(entry) == f"Modification — {admin_user}"


def test_auditlog_immutable_trigger(admin_user: User) -> None:
    entry = record_audit(actor=admin_user, action=AuditAction.LOGIN, target=admin_user)

    with pytest.raises(DatabaseError, match="lecture seule"), transaction.atomic():
        AuditLog.objects.filter(pk=entry.pk).update(target_repr="modifié")
    with pytest.raises(DatabaseError, match="lecture seule"), transaction.atomic():
        AuditLog.objects.filter(pk=entry.pk).delete()

    assert AuditLog.objects.get(pk=entry.pk).target_repr == str(admin_user)


def test_an_audited_user_cannot_be_deleted(admin_user: User) -> None:
    record_audit(actor=admin_user, action=AuditAction.LOGIN, target=admin_user)

    with pytest.raises(DatabaseError), transaction.atomic():
        admin_user.delete()


@pytest.mark.parametrize(
    ("forwarded", "expected"),
    [
        ("41.188.10.2", "41.188.10.2"),
        ("2001:db8::1", "2001:db8::1"),
        ("pas-une-ip", "127.0.0.1"),
        ("fe80::1%x", "127.0.0.1"),
        ("", "127.0.0.1"),
    ],
)
def test_audit_ip_is_always_a_valid_address(
    admin_user: User, settings: Any, forwarded: str, expected: str
) -> None:
    settings.REST_FRAMEWORK = {**settings.REST_FRAMEWORK, "NUM_PROXIES": 1}
    request = Request(APIRequestFactory().post("/", HTTP_X_FORWARDED_FOR=forwarded))

    entry = record_audit(actor=admin_user, action=AuditAction.LOGIN, request=request)

    entry.refresh_from_db()
    assert entry.ip == expected


def test_diff_lists_only_changed_fields(admin_user: User) -> None:
    changes = diff(admin_user, {"first_name": admin_user.first_name, "phone": "+22200000000"})

    assert changes == {"phone": [admin_user.phone, "+22200000000"]}


class AuditFailedError(Exception):
    """Raised in place of the audit insert, to prove the write is rolled back with it."""


def _snapshot() -> tuple[Any, ...]:
    """Every row a write service of this phase can change."""
    users = tuple(
        User.objects.order_by("id").values_list(
            "id", "first_name", "last_name", "phone", "role", "is_active", "password"
        )
    )
    return users, SystemSettings.load().company_name


_SERVICES: dict[str, Callable[[User, User, Any], object]] = {
    "update_profile": lambda admin, _, request: accounts.update_profile(
        user=admin, data={"first_name": "Aïcha"}, request=request
    ),
    "change_password": lambda admin, _, request: accounts.change_password(
        user=admin, new_password="Nouveau-secret-2027", request=request
    ),
    "create_user": lambda admin, _, request: accounts.create_user(
        actor=admin,
        data={
            "email": "nouveau@smartstock.mr",
            "first_name": "Sidi",
            "last_name": "Ely",
            "role": Role.MANAGER,
            "password": "Premier-secret-2026",
        },
        request=request,
    ),
    "update_user": lambda admin, other, request: accounts.update_user(
        actor=admin, user=other, data={"role": Role.ADMIN}, request=request
    ),
    "deactivate_user": lambda admin, other, request: accounts.deactivate_user(
        actor=admin, user=other, request=request
    ),
    "set_password": lambda admin, other, request: accounts.set_password(
        actor=admin, user=other, new_password="Nouveau-secret-2027", request=request
    ),
    "update_settings": lambda admin, _, request: core.update_settings(
        actor=admin, data={"company_name": "Quincaillerie du Ksar"}, request=request
    ),
}


@pytest.mark.parametrize("service", list(_SERVICES))
def test_every_write_service_logs_in_same_transaction(
    service: str, admin_user: User, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Each write service logs once; if the audit insert fails, its write is undone."""
    other = UserFactory(role=Role.MANAGER)
    request = APIRequestFactory().post("/")
    run = _SERVICES[service]

    def failing_audit(**_: Any) -> None:
        raise AuditFailedError

    before = _snapshot()
    with monkeypatch.context() as patch:
        patch.setattr(accounts, "record_audit", failing_audit)
        patch.setattr(core, "record_audit", failing_audit)
        with pytest.raises(AuditFailedError):
            run(admin_user, other, request)
    assert _snapshot() == before
    assert not AuditLog.objects.exists()

    # The failed attempt left its values on the Python objects, not in the database.
    admin_user.refresh_from_db()
    other.refresh_from_db()
    run(admin_user, other, request)

    assert AuditLog.objects.count() == 1
    assert _snapshot() != before
