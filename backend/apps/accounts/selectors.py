"""Reads of the accounts app."""

from django.db.models import QuerySet

from apps.accounts.models import User


def user_list() -> QuerySet[User]:
    """Every account, active or not (filtered by ``UserFilter``), alphabetical by default."""
    return User.objects.order_by("last_name", "first_name", "id")
