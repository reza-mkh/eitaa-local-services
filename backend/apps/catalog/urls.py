from django.urls import path

from apps.catalog.views import (
    CategoryListView,
    CategoryServiceListView,
    ServiceSpecialtyListView,
)


app_name = "catalog"

urlpatterns = [
    path(
        "categories/",
        CategoryListView.as_view(),
        name="category-list",
    ),
    path(
        "categories/<uuid:category_id>/services/",
        CategoryServiceListView.as_view(),
        name="category-service-list",
    ),
    path(
        "services/<uuid:service_id>/specialties/",
        ServiceSpecialtyListView.as_view(),
        name="service-specialty-list",
    ),
]