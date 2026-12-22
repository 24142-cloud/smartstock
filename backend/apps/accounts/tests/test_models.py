import pytest
from django.contrib.auth import authenticate
from django.db import IntegrityError, transaction

from apps.accounts.models import Role, User
from apps.accounts.tests.factories import UserFactory

pytestmark = pytest.mark.django_db


def test_create_user_normalizes_email_and_defaults_to_manager() -> None:
    user = User.objects.create_user("Ahmed.Vall@SmartStock.MR", "Mot-de-passe-solide-42")

    assert user.email == "ahmed.vall@smartstock.mr"
    assert user.role == Role.MANAGER
    assert not user.is_staff
    assert not user.is_superuser
    assert user.check_password("Mot-de-passe-solide-42")


def test_create_user_requires_email() -> None:
    with pytest.raises(ValueError, match="email est obligatoire"):
        User.objects.create_user("", "Mot-de-passe-solide-42")


def test_create_superuser_is_admin_and_staff() -> None:
    user = User.objects.create_superuser("admin@smartstock.mr", "Mot-de-passe-solide-42")

    assert user.role == Role.ADMIN
    assert user.is_admin
    assert user.is_staff
    assert user.is_superuser


def test_create_superuser_refuses_non_staff() -> None:
    with pytest.raises(ValueError, match="super-utilisateur"):
        User.objects.create_superuser("admin@smartstock.mr", "x", is_staff=False)


def test_email_is_unique_regardless_of_case() -> None:
    UserFactory(email="mariem@smartstock.mr")

    with pytest.raises(IntegrityError), transaction.atomic():
        User.objects.create(email="MARIEM@smartstock.mr")


def test_role_check_constraint_in_database() -> None:
    with pytest.raises(IntegrityError), transaction.atomic():
        UserFactory(role="SUPERVISOR")


def test_login_with_any_email_case() -> None:
    UserFactory(email="fatimetou@smartstock.mr", password="Mot-de-passe-solide-42")

    user = authenticate(username="Fatimetou@SmartStock.mr", password="Mot-de-passe-solide-42")

    assert user is not None


def test_str_and_full_name() -> None:
    named = UserFactory.build(first_name="Mariem", last_name="Sidi", email="m@smartstock.mr")
    anonymous = UserFactory.build(first_name="", last_name="", email="x@smartstock.mr")

    assert named.full_name == "Mariem Sidi"
    assert str(named) == "Mariem Sidi"
    assert str(anonymous) == "x@smartstock.mr"
    assert not anonymous.is_admin
