"""factory-boy factories for the catalog, with realistic Mauritanian shop data."""

from decimal import Decimal

import factory
from factory.declarations import Iterator, Sequence, SubFactory

from apps.catalog.models import Category, Product, Supplier


class CategoryFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Category

    name = Sequence(lambda n: f"Catégorie {n}")
    description = "Produits du rayon."


class SupplierFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Supplier

    name = Sequence(lambda n: f"Établissements Ould Ahmed {n}")
    contact_person = "Sidi Mohamed"
    phone = Sequence(lambda n: f"+2224500{n:04d}")
    email = Sequence(lambda n: f"contact{n}@fournisseur.mr")
    address = "Avenue Gamal Abdel Nasser, Nouakchott"
    lead_time_days = 7


class ProductFactory(factory.django.DjangoModelFactory):
    class Meta:
        model = Product

    name = Iterator(["Riz parfumé 5 kg", "Huile végétale 1 L", "Sucre en morceaux 1 kg"])
    reference = Sequence(lambda n: f"PRD-{n:05d}")
    category = SubFactory(CategoryFactory)
    supplier = SubFactory(SupplierFactory)
    unit_price = Decimal("450.00")
    min_threshold = 20
