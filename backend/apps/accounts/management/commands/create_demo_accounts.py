"""``python manage.py create_demo_accounts``: the administrator and gestionnaire demo accounts.

Idempotent: an existing account gets its name, role and password back to the demo values
and is reactivated. The password comes from ``DEMO_PASSWORD``. Reused by ``seed_demo_data``.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any

from django.contrib.auth import password_validation
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.db import transaction

from apps.accounts.models import Role, User


@dataclass(frozen=True)
class DemoAccount:
    email: str
    first_name: str
    last_name: str
    phone: str
    role: Role


DEMO_ACCOUNTS = (
    DemoAccount("admin@smartstock.mr", "Mariem", "Sidi", "+22236000001", Role.ADMIN),
    DemoAccount("gestionnaire@smartstock.mr", "Ahmed", "Vall", "+22236000002", Role.MANAGER),
)


def ensure_demo_accounts(
    password: str, accounts: tuple[DemoAccount, ...] = DEMO_ACCOUNTS
) -> list[User]:
    """Create or reset each of ``accounts``; returns them in the same order."""
    users: list[User] = []
    with transaction.atomic():
        for account in accounts:
            user = User.objects.filter(email__iexact=account.email).first() or User(
                email=account.email
            )
            user.first_name = account.first_name
            user.last_name = account.last_name
            user.phone = account.phone
            user.role = account.role
            user.is_active = True
            user.set_password(password)
            user.save()
            users.append(user)
    return users


class Command(BaseCommand):
    help = "Crée (ou réinitialise) les comptes de démonstration administrateur et gestionnaire."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument(
            "--password",
            help="Mot de passe des comptes (par défaut : variable d'environnement DEMO_PASSWORD).",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        password: str | None = options["password"] or os.environ.get("DEMO_PASSWORD")
        if not password:
            raise CommandError("Définissez DEMO_PASSWORD dans .env (ou passez --password).")
        try:
            password_validation.validate_password(password)
        except ValidationError as error:
            raise CommandError(" ".join(error.messages)) from error

        users = ensure_demo_accounts(password)
        self.stdout.write(self.style.SUCCESS("Comptes de démonstration prêts :"))
        for user in users:
            self.stdout.write(f"  {Role(user.role).label:<22} {user.email}")
        self.stdout.write(f"  Mot de passe : {password}")
