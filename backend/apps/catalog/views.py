"""Catalog endpoints: ``categories/``, ``suppliers/``, ``products/`` (``endpoints.md`` § 4 to 6).

Every active user reads; only administrators write (``IsAdminOrReadOnly``). Views stay
thin: a serializer validates, a service writes, the object is read back through its
selector so the response carries the same annotations as the lists.
"""

from __future__ import annotations

from typing import Any

from django.db.models import Model, QuerySet
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import OpenApiResponse, extend_schema, extend_schema_view
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.serializers import Serializer

from apps.catalog import selectors, services
from apps.catalog.filters import CategoryFilter, ProductFilter, SupplierFilter
from apps.catalog.models import Category, Product, Supplier
from apps.catalog.serializers import (
    CategoryArchivedSerializer,
    CategoryCreateSerializer,
    CategorySerializer,
    CategoryUpdateSerializer,
    ProductArchivedSerializer,
    ProductCreateSerializer,
    ProductDetailSerializer,
    ProductListSerializer,
    ProductUpdateSerializer,
    SupplierArchivedSerializer,
    SupplierCreateSerializer,
    SupplierSerializer,
    SupplierUpdateSerializer,
)
from apps.core.permissions import IsAdminOrReadOnly
from apps.core.serializers import ErrorSerializer
from apps.inventory import selectors as inventory_selectors
from apps.inventory.filters import MovementFilter, SupplyHistoryFilter
from apps.inventory.serializers import (
    LeadTimeQuerySerializer,
    LeadTimeStatsSerializer,
    MovementSerializer,
    StockHistoryQuerySerializer,
    StockHistorySerializer,
    SupplyEntrySerializer,
)
from apps.inventory.views import MOVEMENT_ORDERING, MOVEMENT_SEARCH

E400 = OpenApiResponse(ErrorSerializer, description="Données invalides.")
E401 = OpenApiResponse(ErrorSerializer, description="Non authentifié.")
E403 = OpenApiResponse(ErrorSerializer, description="Réservé aux administrateurs.")
E404 = OpenApiResponse(ErrorSerializer, description="Introuvable.")


def _conflict(description: str) -> OpenApiResponse:
    return OpenApiResponse(ErrorSerializer, description=description)


class CatalogViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet,
):
    """Shared behaviour: list filters only apply to lists (a detail URL always answers,
    archived or not); writes go through ``create_service`` / ``update_service`` /
    ``delete_service``."""

    permission_classes = [IsAdminOrReadOnly]
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]
    create_serializer: type[Serializer]
    update_serializer: type[Serializer]
    archived_serializer: type[Serializer]
    list_actions = ("list",)

    def filter_queryset(self, queryset: QuerySet[Any]) -> QuerySet[Any]:
        if self.action not in self.list_actions:
            return queryset
        return super().filter_queryset(queryset)

    # Services, set by each subclass.
    def create_service(self, request: Request, data: dict[str, Any]) -> Model:
        raise NotImplementedError

    def update_service(self, request: Request, obj: Any, data: dict[str, Any]) -> Model:
        raise NotImplementedError

    def delete_service(self, request: Request, obj: Any) -> services.DeleteResult:
        raise NotImplementedError

    def _read(self, obj: Model) -> Response:
        fresh = self.get_queryset().get(pk=obj.pk)
        return Response(self.get_serializer(fresh).data)

    def create(self, request: Request) -> Response:
        serializer = self.create_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        obj = self.create_service(request, dict(serializer.validated_data))  # pyright: ignore[reportArgumentType]
        response = self._read(obj)
        response.status_code = status.HTTP_201_CREATED
        return response

    def partial_update(self, request: Request, pk: str | None = None) -> Response:
        obj = self.get_object()
        serializer = self.update_serializer(obj, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        return self._read(self.update_service(request, obj, dict(serializer.validated_data)))  # pyright: ignore[reportArgumentType]

    def destroy(self, request: Request, pk: str | None = None) -> Response:
        result = self.delete_service(request, self.get_object())
        if not result.archived:
            return Response(status=status.HTTP_204_NO_CONTENT)
        fresh = self.get_queryset().get(pk=result.obj.pk)
        body = self.archived_serializer({"result": "archived", "object": fresh}).data
        return Response(body, status=status.HTTP_200_OK)


def _crud_schema(
    *,
    tag: str,
    noun: str,
    read: type[Serializer],
    create: type[Serializer],
    update: type[Serializer],
    archived: type[Serializer],
    delete_conflict: str,
    list_description: str,
) -> Any:
    tags = [tag]
    return extend_schema_view(
        list=extend_schema(summary=f"Lister les {noun}s", description=list_description, tags=tags),
        retrieve=extend_schema(
            summary=f"Détail d'un {noun}" if noun != "catégorie" else "Détail d'une catégorie",
            tags=tags,
            responses={200: read, 401: E401, 404: E404},
        ),
        create=extend_schema(
            summary=f"Créer {'une' if noun == 'catégorie' else 'un'} {noun}",
            tags=tags,
            request=create,
            responses={201: read, 400: E400, 401: E401, 403: E403},
        ),
        partial_update=extend_schema(
            summary=f"Modifier, archiver ou restaurer {'une' if noun == 'catégorie' else 'un'} "
            f"{noun}",
            description="`is_active: false` archive (mêmes règles que la suppression), "
            "`is_active: true` restaure.",
            tags=tags,
            request=update,
            responses={
                200: read,
                400: E400,
                401: E401,
                403: E403,
                404: E404,
                409: _conflict(delete_conflict),
            },
        ),
        destroy=extend_schema(
            summary=f"Supprimer {'une' if noun == 'catégorie' else 'un'} {noun}",
            description=(
                "Supprimé (204) si rien ne le référence, sinon archivé (200) pour garder "
                f"l'historique. 409 : {delete_conflict}"
            ),
            tags=tags,
            responses={
                200: archived,
                204: None,
                401: E401,
                403: E403,
                404: E404,
                409: _conflict(delete_conflict),
            },
        ),
    )


# ─── Categories ───────────────────────────────────────────────────────


@_crud_schema(
    tag="Catégories",
    noun="catégorie",
    read=CategorySerializer,
    create=CategoryCreateSerializer,
    update=CategoryUpdateSerializer,
    archived=CategoryArchivedSerializer,
    delete_conflict="des produits actifs y sont rattachés (le message donne leur nombre).",
    list_description="Catégories actives par défaut (`is_active=false` : archivées), avec le "
    "nombre de produits actifs.",
)
class CategoryViewSet(CatalogViewSet):
    create_serializer = CategoryCreateSerializer
    update_serializer = CategoryUpdateSerializer
    archived_serializer = CategoryArchivedSerializer
    list_actions = ("list", "products")

    # ``products/`` lists products: it takes their filters, search and ordering.
    @property
    def filterset_class(self) -> Any:  # pyright: ignore[reportIncompatibleVariableOverride]
        return ProductFilter if self.action == "products" else CategoryFilter

    @property
    def search_fields(self) -> list[str]:
        return PRODUCT_SEARCH if self.action == "products" else ["name"]

    @property
    def ordering_fields(self) -> list[str]:
        return PRODUCT_ORDERING if self.action == "products" else ["name", "product_count"]

    @property
    def ordering(self) -> list[str]:
        return ["name", "id"]

    def get_queryset(self):  # pyright: ignore[reportIncompatibleMethodOverride]
        if self.action == "products":
            return selectors.product_list()
        return selectors.category_list()

    def get_serializer_class(self):  # pyright: ignore[reportIncompatibleMethodOverride]
        return ProductListSerializer if self.action == "products" else CategorySerializer

    def create_service(self, request: Request, data: dict[str, Any]) -> Category:
        return services.create_category(actor=request.user, data=data, request=request)

    def update_service(self, request: Request, obj: Category, data: dict[str, Any]) -> Category:
        return services.update_category(
            actor=request.user, category=obj, data=data, request=request
        )

    def delete_service(self, request: Request, obj: Category) -> services.DeleteResult:
        return services.delete_category(actor=request.user, category=obj, request=request)

    @extend_schema(
        summary="Produits d'une catégorie",
        description="Mêmes filtres, recherche et tri que `products/`.",
        tags=["Catégories"],
        responses={200: ProductListSerializer(many=True), 401: E401, 404: E404},
    )
    @action(detail=True, methods=["get"])
    def products(self, request: Request, pk: str | None = None) -> Response:
        category = get_object_or_404(Category, pk=pk)
        queryset = self.filter_queryset(self.get_queryset().filter(category=category))
        page = self.paginate_queryset(queryset)
        return self.get_paginated_response(ProductListSerializer(page, many=True).data)


# ─── Suppliers ────────────────────────────────────────────────────────


@_crud_schema(
    tag="Fournisseurs",
    noun="fournisseur",
    read=SupplierSerializer,
    create=SupplierCreateSerializer,
    update=SupplierUpdateSerializer,
    archived=SupplierArchivedSerializer,
    delete_conflict="des produits actifs lui sont associés ou des commandes sont en cours chez "
    "lui (le message donne leur nombre).",
    list_description="Fournisseurs actifs par défaut (`is_active=false` : archivés), avec le "
    "nombre de produits actifs fournis. Recherche : nom, interlocuteur, téléphone, email.",
)
class SupplierViewSet(CatalogViewSet):
    create_serializer = SupplierCreateSerializer
    update_serializer = SupplierUpdateSerializer
    archived_serializer = SupplierArchivedSerializer
    list_actions = ("list", "supply_history")

    # ``supply-history/`` lists entries: it takes their filters and ordering.
    @property
    def filterset_class(self) -> Any:  # pyright: ignore[reportIncompatibleVariableOverride]
        return SupplyHistoryFilter if self.action == "supply_history" else SupplierFilter

    @property
    def search_fields(self) -> list[str]:
        if self.action == "supply_history":
            return ["product__name", "product__reference"]
        return ["name", "contact_person", "phone", "email"]

    @property
    def ordering_fields(self) -> list[str]:
        if self.action == "supply_history":
            return ["occurred_at"]
        return ["name", "lead_time_days", "product_count"]

    @property
    def ordering(self) -> list[str]:
        return ["-occurred_at", "-id"] if self.action == "supply_history" else ["name", "id"]

    def get_queryset(self):  # pyright: ignore[reportIncompatibleMethodOverride]
        if self.action == "supply_history":
            return inventory_selectors.movement_list()
        return selectors.supplier_list()

    def get_serializer_class(self):  # pyright: ignore[reportIncompatibleMethodOverride]
        return SupplyEntrySerializer if self.action == "supply_history" else SupplierSerializer

    @extend_schema(
        summary="Historique d'approvisionnement",
        description="Entrées de stock venant du fournisseur, la plus récente d'abord, avec leur "
        "commande et leur coût quand elles viennent d'une réception. `date_from` / `date_to` "
        "portent sur `occurred_at`.",
        tags=["Fournisseurs"],
        responses={200: SupplyEntrySerializer(many=True), 400: E400, 401: E401, 404: E404},
    )
    @action(detail=True, methods=["get"], url_path="supply-history")
    def supply_history(self, request: Request, pk: str | None = None) -> Response:
        supplier = get_object_or_404(Supplier, pk=pk)
        queryset = self.filter_queryset(inventory_selectors.supply_history(supplier))
        page = self.paginate_queryset(queryset)
        return self.get_paginated_response(SupplyEntrySerializer(page, many=True).data)

    @extend_schema(
        summary="Délai de livraison mesuré",
        description="Délai commande → réception complète des commandes reçues sur les `months` "
        "derniers mois (12 par défaut) : moyenne, écart type, nombre de livraisons, "
        "ponctualité. Le délai effectif est la moyenne mesurée dès 3 commandes reçues, sinon "
        "le délai déclaré.",
        tags=["Fournisseurs"],
        parameters=[LeadTimeQuerySerializer],
        responses={200: LeadTimeStatsSerializer, 400: E400, 401: E401, 404: E404},
    )
    @action(detail=True, methods=["get"], url_path="lead-time-stats")
    def lead_time_stats(self, request: Request, pk: str | None = None) -> Response:
        supplier = get_object_or_404(Supplier, pk=pk)
        query = LeadTimeQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        stats = inventory_selectors.lead_time_stats(supplier, query.validated_data["months"])  # pyright: ignore[reportIndexIssue]
        return Response(LeadTimeStatsSerializer(stats).data)

    def create_service(self, request: Request, data: dict[str, Any]) -> Supplier:
        return services.create_supplier(actor=request.user, data=data, request=request)

    def update_service(self, request: Request, obj: Supplier, data: dict[str, Any]) -> Supplier:
        return services.update_supplier(
            actor=request.user, supplier=obj, data=data, request=request
        )

    def delete_service(self, request: Request, obj: Supplier) -> services.DeleteResult:
        return services.delete_supplier(actor=request.user, supplier=obj, request=request)


# ─── Products ─────────────────────────────────────────────────────────

PRODUCT_SEARCH = ["name", "reference"]
PRODUCT_ORDERING = ["name", "reference", "quantity", "unit_price", "stock_value", "updated_at"]


@_crud_schema(
    tag="Produits",
    noun="produit",
    read=ProductDetailSerializer,
    create=ProductCreateSerializer,
    update=ProductUpdateSerializer,
    archived=ProductArchivedSerializer,
    delete_conflict="il reste du stock, ou il figure sur une commande en cours.",
    list_description="Produits actifs par défaut (`is_active=false` : archivés). Recherche "
    "insensible à la casse sur le nom et la référence. `stock_status` : `ok` (au-dessus du "
    "seuil), `low` (entre 1 et le seuil), `out` (0).",
)
class ProductViewSet(CatalogViewSet):
    create_serializer = ProductCreateSerializer
    update_serializer = ProductUpdateSerializer
    archived_serializer = ProductArchivedSerializer
    list_actions = ("list", "movements")

    # ``movements/`` lists movements: it takes their filters, search and ordering.
    @property
    def filterset_class(self) -> Any:  # pyright: ignore[reportIncompatibleVariableOverride]
        return MovementFilter if self.action == "movements" else ProductFilter

    @property
    def search_fields(self) -> list[str]:
        return MOVEMENT_SEARCH if self.action == "movements" else PRODUCT_SEARCH

    @property
    def ordering_fields(self) -> list[str]:
        return MOVEMENT_ORDERING if self.action == "movements" else PRODUCT_ORDERING

    @property
    def ordering(self) -> list[str]:
        return ["-occurred_at", "-id"] if self.action == "movements" else ["name", "id"]

    def get_queryset(self):  # pyright: ignore[reportIncompatibleMethodOverride]
        if self.action == "movements":
            return inventory_selectors.movement_list()
        return selectors.product_list()

    def get_serializer_class(self):  # pyright: ignore[reportIncompatibleMethodOverride]
        if self.action == "movements":
            return MovementSerializer
        return ProductListSerializer if self.action == "list" else ProductDetailSerializer

    def create_service(self, request: Request, data: dict[str, Any]) -> Product:
        initial_quantity = data.pop("initial_quantity", None)
        return services.create_product(
            actor=request.user, data=data, request=request, initial_quantity=initial_quantity
        )

    def update_service(self, request: Request, obj: Product, data: dict[str, Any]) -> Product:
        return services.update_product(actor=request.user, product=obj, data=data, request=request)

    def delete_service(self, request: Request, obj: Product) -> services.DeleteResult:
        return services.delete_product(actor=request.user, product=obj, request=request)

    @extend_schema(
        summary="Mouvements d'un produit",
        description="Mêmes filtres, recherche et tri que `movements/`.",
        tags=["Produits"],
        responses={200: MovementSerializer(many=True), 401: E401, 404: E404},
    )
    @action(detail=True, methods=["get"])
    def movements(self, request: Request, pk: str | None = None) -> Response:
        product = get_object_or_404(Product, pk=pk)
        queryset = self.filter_queryset(self.get_queryset().filter(product=product))
        page = self.paginate_queryset(queryset)
        return self.get_paginated_response(MovementSerializer(page, many=True).data)

    @extend_schema(
        summary="Historique du niveau de stock",
        description="Stock en fin de journée sur les `days` derniers jours (180 par défaut, "
        "730 au plus), avec le seuil minimal.",
        tags=["Produits"],
        parameters=[StockHistoryQuerySerializer],
        responses={200: StockHistorySerializer, 400: E400, 401: E401, 404: E404},
    )
    @action(detail=True, methods=["get"], url_path="stock-history")
    def stock_history(self, request: Request, pk: str | None = None) -> Response:
        product = get_object_or_404(Product, pk=pk)
        query = StockHistoryQuerySerializer(data=request.query_params)
        query.is_valid(raise_exception=True)
        history = inventory_selectors.stock_history(product, query.validated_data["days"])  # pyright: ignore[reportIndexIssue]
        return Response(StockHistorySerializer(history).data)
