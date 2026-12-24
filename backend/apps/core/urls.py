from django.urls import URLPattern, URLResolver, path
from rest_framework.routers import SimpleRouter

from apps.core.views import AuditLogViewSet, HealthView, PublicSettingsView, SettingsView

app_name = "core"

router = SimpleRouter()
router.register("audit-logs", AuditLogViewSet, basename="audit-log")

urlpatterns: list[URLPattern | URLResolver] = [
    path("health/", HealthView.as_view(), name="health"),
    path("settings/", SettingsView.as_view(), name="settings"),
    path("settings/public/", PublicSettingsView.as_view(), name="settings-public"),
    *router.urls,
]
