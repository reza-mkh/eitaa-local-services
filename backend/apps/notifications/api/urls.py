from django.urls import path

from .views import (
    NotificationListView,
    NotificationActionView,
)


app_name = "notifications"

urlpatterns = [
    path(
        "",
        NotificationListView.as_view(),
        name="notification-list",
    ),
    path(
        "<uuid:notification_id>/",
        NotificationActionView.as_view(),
        name="notification-action",
    ),
]