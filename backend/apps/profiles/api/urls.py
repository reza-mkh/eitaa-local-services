from django.urls import path

from apps.profiles.api.views import SpecialistProfileView


app_name = "profiles"

urlpatterns = [
    path("me/", SpecialistProfileView.as_view(), name="my-profile"),
]