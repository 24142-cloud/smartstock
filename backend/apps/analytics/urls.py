from django.urls import URLPattern, URLResolver

app_name = "analytics"

# Endpoints of this app are added with their feature (see docs/api/endpoints.md).
urlpatterns: list[URLPattern | URLResolver] = []
