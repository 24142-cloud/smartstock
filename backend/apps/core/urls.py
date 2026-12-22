from django.urls import URLPattern, path

from apps.core.views import HealthView

app_name = "core"

urlpatterns: list[URLPattern] = [
    path("health/", HealthView.as_view(), name="health"),
]
