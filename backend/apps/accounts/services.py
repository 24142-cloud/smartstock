"""Write services for authentication and user management.

Every write runs in one transaction with its audit entry (``endpoints.md`` § 1.7).
Passwords never appear in the audit log.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from django.contrib.auth import authenticate
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import AuthenticationFailed, PermissionDenied
from rest_framework.request import Request
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.token_blacklist.models import BlacklistedToken, OutstandingToken
from rest_framework_simplejwt.tokens import RefreshToken

from apps.accounts.models import Role, User
from apps.core.exceptions import DomainError
from apps.core.models import AuditAction
from apps.core.services import diff, record_audit

LOGIN_FAILED_MESSAGE = "Email ou mot de passe incorrect."
INVALID_REFRESH_MESSAGE = "Session expirée ou révoquée. Reconnectez-vous."


@dataclass(frozen=True)
class TokenPair:
    access: str
    refresh: str


def issue_tokens(user: User) -> TokenPair:
    """A new refresh / access pair. The ``role`` claim lets the Next.js proxy route pages
    without an API call; it is UX only — every endpoint checks the role in the database."""
    refresh = RefreshToken.for_user(user)
    refresh["role"] = user.role
    return TokenPair(access=str(refresh.access_token), refresh=str(refresh))


def login(*, email: str, password: str, request: Request) -> tuple[User, TokenPair]:
    """Check the credentials, record ``LOGIN`` / ``LOGIN_FAILED`` and return new tokens.

    An unknown email, a wrong password and a deactivated account get the same message,
    so the endpoint does not reveal which accounts exist.
    """
    user = authenticate(request, username=email.strip(), password=password)
    if not isinstance(user, User):
        known = User.objects.filter(email__iexact=email.strip()).first()
        record_audit(
            actor=None,
            action=AuditAction.LOGIN_FAILED,
            target=known,
            target_repr=email.strip()[:255],
            request=request,
        )
        raise AuthenticationFailed(LOGIN_FAILED_MESSAGE)

    with transaction.atomic():
        user.last_login = timezone.now()
        user.save(update_fields=["last_login"])
        tokens = issue_tokens(user)
        record_audit(actor=user, action=AuditAction.LOGIN, target=user, request=request)
    return user, tokens


def refresh_tokens(raw_refresh: str) -> TokenPair:
    """Rotate a refresh token: the old one is blacklisted, a new pair is returned."""
    try:
        user_id = RefreshToken(raw_refresh)["user_id"]  # pyright: ignore[reportArgumentType]
    except (TokenError, KeyError) as error:
        raise AuthenticationFailed(INVALID_REFRESH_MESSAGE) from error
    with transaction.atomic():
        # The user row lock serialises rotations, password changes and deactivation:
        # the same refresh token used twice at once yields one new pair, not two.
        user = User.objects.select_for_update().filter(pk=user_id, is_active=True).first()
        try:
            old = RefreshToken(raw_refresh)  # pyright: ignore[reportArgumentType]
        except TokenError as error:
            raise AuthenticationFailed(INVALID_REFRESH_MESSAGE) from error
        if user is None:
            raise AuthenticationFailed(INVALID_REFRESH_MESSAGE)
        # Every refresh token is recorded at issue (``RefreshToken.for_user``).
        outstanding = OutstandingToken.objects.filter(jti=old["jti"]).first()
        if outstanding is None:
            raise AuthenticationFailed(INVALID_REFRESH_MESSAGE)
        _, created = BlacklistedToken.objects.get_or_create(token=outstanding)
        if not created:
            raise AuthenticationFailed(INVALID_REFRESH_MESSAGE)
        return issue_tokens(user)


def logout(*, user: User, raw_refresh: str, request: Request) -> None:
    """Blacklist the session's refresh token and record ``LOGOUT``."""
    try:
        token = RefreshToken(raw_refresh)  # pyright: ignore[reportArgumentType]
    except TokenError as error:
        raise AuthenticationFailed(INVALID_REFRESH_MESSAGE) from error
    if str(token.get("user_id")) != str(user.pk):
        raise AuthenticationFailed(INVALID_REFRESH_MESSAGE)
    with transaction.atomic():
        token.blacklist()
        record_audit(actor=user, action=AuditAction.LOGOUT, target=user, request=request)


def revoke_all_tokens(user: User) -> None:
    """Blacklist every refresh token of ``user`` still outstanding (all sessions end)."""
    outstanding = OutstandingToken.objects.filter(user=user, blacklistedtoken__isnull=True)
    BlacklistedToken.objects.bulk_create(
        [BlacklistedToken(token=token) for token in outstanding], ignore_conflicts=True
    )


def update_profile(*, user: User, data: dict[str, Any], request: Request) -> User:
    """``PATCH auth/me/``: name and phone of the signed-in user."""
    changes = diff(user, data)
    if not changes:
        return user
    with transaction.atomic():
        for field, value in data.items():
            setattr(user, field, value)
        user.save(update_fields=list(changes))
        record_audit(
            actor=user, action=AuditAction.UPDATE, target=user, changes=changes, request=request
        )
    return user


def change_password(*, user: User, new_password: str, request: Request) -> None:
    """Change one's own password; every refresh token is revoked (the BFF signs in again)."""
    with transaction.atomic():
        user = User.objects.select_for_update().get(pk=user.pk)
        user.set_password(new_password)
        user.save(update_fields=["password"])
        revoke_all_tokens(user)
        record_audit(actor=user, action=AuditAction.PASSWORD_CHANGE, target=user, request=request)


# ─── User management (administrators) ─────────────────────────────────


def _active_admin_count(excluding: User | None = None) -> int:
    admins = User.objects.filter(role=Role.ADMIN, is_active=True)
    if excluding is not None:
        admins = admins.exclude(pk=excluding.pk)
    return admins.count()


def _check_manageable(*, actor: User, user: User) -> None:
    """Django superusers and staff accounts reach ``/admin/``: only a superuser manages them.

    Otherwise an application administrator could reset their password and take over the
    Django administration.
    """
    if (user.is_superuser or user.is_staff) and not actor.is_superuser:
        raise PermissionDenied(
            "Ce compte technique (administration Django) ne peut pas être modifié depuis "
            "l'application."
        )


def create_user(*, actor: User, data: dict[str, Any], request: Request) -> User:
    password = data.pop("password")
    with transaction.atomic():
        user = User.objects.create_user(password=password, **data)
        record_audit(
            actor=actor,
            action=AuditAction.CREATE,
            target=user,
            changes={field: [None, str(value)] for field, value in data.items()},
            request=request,
        )
    return user


def update_user(*, actor: User, user: User, data: dict[str, Any], request: Request) -> User:
    """``PATCH users/{id}/``: profile, role and status.

    ``is_active`` goes through :func:`deactivate_user` / :func:`reactivate_user`, so the
    same rules apply whichever endpoint is used.
    """
    is_active = data.pop("is_active", None)
    with transaction.atomic():
        user = User.objects.select_for_update().get(pk=user.pk)
        _check_manageable(actor=actor, user=user)
        if data.get("role") == Role.MANAGER and user.role == Role.ADMIN:
            _check_keeps_an_admin(actor=actor, user=user, action="retirer le rôle Administrateur")
        changes = diff(user, data)
        if changes:
            for field, value in data.items():
                setattr(user, field, value)
            user.save(update_fields=list(changes))
            if "role" in changes:
                # The role is in the token claims: end the sessions opened with the old one.
                revoke_all_tokens(user)
            record_audit(
                actor=actor,
                action=AuditAction.UPDATE,
                target=user,
                changes=changes,
                request=request,
            )
        if is_active is False and user.is_active:
            user = deactivate_user(actor=actor, user=user, request=request)
        elif is_active is True and not user.is_active:
            user = reactivate_user(actor=actor, user=user, request=request)
    return user


def _check_keeps_an_admin(*, actor: User, user: User, action: str) -> None:
    if user.pk == actor.pk:
        raise DomainError(f"Vous ne pouvez pas {action} sur votre propre compte.")
    if user.role == Role.ADMIN and user.is_active and _active_admin_count(excluding=user) == 0:
        raise DomainError(
            f"Impossible de {action} : c'est le dernier administrateur actif.", field="role"
        )


def deactivate_user(*, actor: User, user: User, request: Request) -> User:
    """« Supprimer » a user = deactivate (the account stays in the history); sessions end."""
    with transaction.atomic():
        user = User.objects.select_for_update().get(pk=user.pk)
        _check_manageable(actor=actor, user=user)
        if not user.is_active:
            return user
        _check_keeps_an_admin(actor=actor, user=user, action="désactiver ce compte")
        user.is_active = False
        user.save(update_fields=["is_active"])
        revoke_all_tokens(user)
        record_audit(
            actor=actor,
            action=AuditAction.ARCHIVE,
            target=user,
            changes={"is_active": [True, False]},
            request=request,
        )
    return user


def reactivate_user(*, actor: User, user: User, request: Request) -> User:
    with transaction.atomic():
        user = User.objects.select_for_update().get(pk=user.pk)
        _check_manageable(actor=actor, user=user)
        if user.is_active:
            return user
        user.is_active = True
        user.save(update_fields=["is_active"])
        record_audit(
            actor=actor,
            action=AuditAction.UPDATE,
            target=user,
            changes={"is_active": [False, True]},
            request=request,
        )
    return user


def set_password(*, actor: User, user: User, new_password: str, request: Request) -> None:
    """An administrator resets a forgotten password; the user's sessions end."""
    with transaction.atomic():
        user = User.objects.select_for_update().get(pk=user.pk)
        _check_manageable(actor=actor, user=user)
        user.set_password(new_password)
        user.save(update_fields=["password"])
        revoke_all_tokens(user)
        record_audit(
            actor=actor,
            action=AuditAction.PASSWORD_CHANGE,
            target=user,
            changes={"by_admin": True},
            request=request,
        )
