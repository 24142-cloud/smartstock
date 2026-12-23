from django.urls import URLPattern, path

from apps.core.views import HealthView, PublicSettingsView, SettingsView

app_name = "core"

urlpatterns: list[URLPattern] = [
    path("health/", HealthView.as_view(), name="health"),
    path("settings/", SettingsView.as_view(), name="settings"),
    path("settings/public/", PublicSettingsView.as_view(), name="settings-public"),
]
