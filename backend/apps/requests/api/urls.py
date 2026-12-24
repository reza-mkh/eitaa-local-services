from django.urls import path

from .views import (
    FinalAgreementListCreateView,
    FinalAgreementResponseView,
    RequestImageView,
    ServiceRequestListCreateView,
    CompleteServiceRequestView,
    CancelServiceRequestView,
    GrantSpecialistPermissionView,
)


app_name = "requests"

urlpatterns = [
    path(
        "",
        ServiceRequestListCreateView.as_view(),
        name="request-list-create",
    ),
    path(
        "images/<uuid:image_id>/",
        RequestImageView.as_view(),
        name="request-image",
    ),
    path(
        "final-agreements/",
        FinalAgreementListCreateView.as_view(),
        name="final-agreement-list-create",
    ),
    path(
        "final-agreements/<uuid:agreement_id>/respond/",
        FinalAgreementResponseView.as_view(),
        name="final-agreement-respond",
    ),
    path(
        "<uuid:request_id>/complete/",
        CompleteServiceRequestView.as_view(),
        name="request-complete",
    ),
    path(
        "<uuid:request_id>/cancel/",
        CancelServiceRequestView.as_view(),
        name="request-cancel",
    ),
    path(
        "<uuid:request_id>/specialist-permissions/",
        GrantSpecialistPermissionView.as_view(),
        name="specialist-permission-grant",
    ),

]