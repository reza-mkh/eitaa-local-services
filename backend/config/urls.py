from django.contrib import admin
from django.urls import include, path


urlpatterns = [
    path("admin/", admin.site.urls),

    path(
        "api/v1/accounts/",
        include("apps.accounts.api.urls"),
    ),
    path(
        "api/v1/catalog/",
        include("apps.catalog.urls"),
    ),
    path(
        "api/v1/profiles/",
        include("apps.profiles.api.urls"),
    ),
    path(
        "api/v1/requests/",
        include("apps.requests.api.urls"),
    ),
    path(
        "api/v1/offers/",
        include("apps.offers.api.urls"),
    ),
    path(
        "api/v1/conversations/",
        include("apps.conversations.api.urls"),
    ),
    path(
        "api/v1/locations/",
        include("apps.locations.urls"),
    ),
    path(
        "api/v1/notifications/",
        include("apps.notifications.api.urls"),
    ),
]