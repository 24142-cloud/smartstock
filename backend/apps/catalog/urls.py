from django.urls import URLPattern, URLResolver
from rest_framework.routers import SimpleRouter

from apps.catalog.views import CategoryViewSet, ProductViewSet, SupplierViewSet

app_name = "catalog"

router = SimpleRouter()
router.register("categories", CategoryViewSet, basename="category")
router.register("suppliers", SupplierViewSet, basename="supplier")
router.register("products", ProductViewSet, basename="product")

urlpatterns: list[URLPattern | URLResolver] = [*router.urls]
