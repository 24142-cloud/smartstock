"""Root URL configuration.

- ``/api/v1/``  — REST API (one include per app)
- ``/api/schema/`` and ``/api/docs/`` — OpenAPI 3 schema and Swagger UI
- ``/admin/`` — Django admin (operations only)
"""

from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

api_v1 = [
    path("", include("apps.core.urls")),
    path("", include("apps.accounts.urls")),
    path("", include("apps.catalog.urls")),
    path("", include("apps.inventory.urls")),
    path("", include("apps.analytics.urls")),
    path("", include("apps.dashboard.urls")),
    path("", include("apps.reports.urls")),
]

urlpatterns = [
    path("api/v1/", include(api_v1)),
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="docs"),
    path("admin/", admin.site.urls),
]

handler404 = "apps.core.views.not_found"
handler500 = "apps.core.views.server_error"
