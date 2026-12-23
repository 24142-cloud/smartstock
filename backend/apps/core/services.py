"""Write services of the core app: the audit log and the system settings."""

from __future__ import annotations

import ipaddress
from typing import Any

from django.db import models, transaction
from rest_framework.request import Request

from apps.core.models import AuditAction, AuditLog, SystemSettings


def client_ip(request: Request | None) -> str | None:
    """The client's IP address, as seen by the throttles, or ``None``.

    Requests come through the Next.js BFF, which forwards the browser's address in
    ``X-Forwarded-For``; DRF's ``NUM_PROXIES`` setting says how many proxies to trust.
    A forwarded value that is not an IP address falls back to the connection's address,
    so the audit row is always written.
    """
    if request is None:
        return None
    # Same rule as DRF's throttles (``BaseThrottle.get_ident``), so audit and limits agree.
    from rest_framework.throttling import BaseThrottle

    for candidate in (BaseThrottle().get_ident(request), request.META.get("REMOTE_ADDR")):
        try:
            address = ipaddress.ip_address(str(candidate).strip())
        except ValueError:
            continue
        # PostgreSQL's inet type has no IPv6 zone (``fe80::1%eth0``).
        if getattr(address, "scope_id", None) is None:
            return str(address)
    return None


def record_audit(
    *,
    actor: Any | None,
    action: AuditAction,
    target: models.Model | None = None,
    changes: dict[str, Any] | None = None,
    request: Request | None = None,
    target_repr: str = "",
) -> AuditLog:
    """Append one entry to the audit log (call it inside the write's transaction).

    ``changes`` is ``{"field": [before, after]}`` or the data of the operation; it never
    holds a password.
    """
    return AuditLog.objects.create(
        actor=actor if actor is not None and getattr(actor, "pk", None) else None,
        action=action,
        target_type=target._meta.label_lower if target is not None else "",
        target_id=target.pk if target is not None else None,
        target_repr=(target_repr or (str(target) if target is not None else ""))[:255],
        changes=changes or {},
        ip=client_ip(request),
    )


def diff(instance: models.Model, data: dict[str, Any]) -> dict[str, list[Any]]:
    """``{"field": [before, after]}`` for the fields of ``data`` that would change."""
    changes: dict[str, list[Any]] = {}
    for field, value in data.items():
        before = getattr(instance, field)
        if before != value:
            changes[field] = [jsonable(before), jsonable(value)]
    return changes


def jsonable(value: Any) -> Any:
    """A value as stored in ``AuditLog.changes`` (JSON scalars; anything else as text)."""
    if value is None or isinstance(value, bool | int | float | str):
        return value
    return str(value)


def update_settings(*, actor: Any, data: dict[str, Any], request: Request) -> SystemSettings:
    """``PATCH settings/``: one ``SETTINGS_CHANGE`` entry with the before / after values."""
    with transaction.atomic():
        instance = SystemSettings.objects.select_for_update().get(pk=SystemSettings.SINGLETON_ID)
        changes = diff(instance, data)
        if not changes:
            return instance
        for field, value in data.items():
            setattr(instance, field, value)
        instance.updated_by = actor
        instance.save()
        record_audit(
            actor=actor,
            action=AuditAction.SETTINGS_CHANGE,
            target=instance,
            changes=changes,
            request=request,
        )
    return instance
