
from django.urls import path

from .views import (
    CurrentUserView,
    EitaaAuthenticationView,
    csrf_token_view,
)

app_name = "accounts"

urlpatterns = [
    path("auth/eitaa/", EitaaAuthenticationView.as_view(), name="eitaa-auth"),
    path("csrf/", csrf_token_view, name="csrf-token"),
    path("me/", CurrentUserView.as_view(), name="current-user"),
]
