from django.urls import path

from .views import (
    ConversationActionView,
    ConversationListCreateView,
)

app_name = "conversations"

urlpatterns = [
    path(
        "",
        ConversationListCreateView.as_view(),
        name="conversation-list-create",
    ),
    path(
        "<uuid:conversation_id>/<str:action>/",
        ConversationActionView.as_view(),
        name="conversation-action",
    ),
]