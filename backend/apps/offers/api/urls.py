from django.urls import path
from .views import (
    OfferDetailView,
    OfferListCreateView,
    OfferSelectionView,
)

app_name = "offers"

urlpatterns = [
    path("", OfferListCreateView.as_view(), name="offer-list-create"),
    path(
        "<uuid:offer_id>/select/",
        OfferSelectionView.as_view(),
        name="offer-select",
    ),
    path("<uuid:offer_id>/", OfferDetailView.as_view(), name="offer-detail"),
]
