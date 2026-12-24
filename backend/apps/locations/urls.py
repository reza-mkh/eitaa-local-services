from django.urls import path

from apps.locations.views import (
    CountryListView,
    ProvinceListView,
    CountyListView,
    CityListView,
    NeighborhoodListView,
)


app_name = "locations"

urlpatterns = [
    path(
        "countries/",
        CountryListView.as_view(),
        name="country-list",
    ),
    path(
        "provinces/",
        ProvinceListView.as_view(),
        name="province-list",
    ),
    path(
        "counties/",
        CountyListView.as_view(),
        name="county-list",
    ),
    path(
        "cities/",
        CityListView.as_view(),
        name="city-list",
    ),
    path(
        "neighborhoods/",
        NeighborhoodListView.as_view(),
        name="neighborhood-list",
    ),
]