"""factory-boy factories for accounts."""

import factory
from factory.declarations import Sequence
from factory.faker import Faker

from apps.accounts.models import Role, User


class UserFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = User
        skip_postgeneration_save = True

    email = Sequence(lambda n: f"utilisateur{n}@smartstock.mr")
    first_name = Faker("first_name", locale="fr_FR")
    last_name = Faker("last_name", locale="fr_FR")
    phone = Sequence(lambda n: f"+2223600{n:04d}")
    role = Role.MANAGER
    password = factory.django.Password("Mot-de-passe-solide-42")
