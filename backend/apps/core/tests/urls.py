from django.urls import include, path

from apps.core.tests import views

urlpatterns = [
    path("api/v1/test/validation/", views.ValidationView.as_view()),
    path("api/v1/test/raise/", views.RaiseView.as_view()),
    path("api/v1/test/protected/", views.ProtectedView.as_view()),
    path("api/v1/test/numbers/", views.NumbersView.as_view()),
    path("", include("config.urls")),
]

handler404 = "apps.core.views.not_found"
handler500 = "apps.core.views.server_error"
