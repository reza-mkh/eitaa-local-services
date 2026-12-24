from django.contrib import admin

from .models import Conversation


@admin.register(Conversation)
class ConversationAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "service_request",
        "specialist",
        "requested_by",
        "status",
        "requested_at",
        "responded_at",
        "closed_at",
    )
    list_filter = ("status", "requested_at")
    search_fields = (
        "id",
        "service_request__title",
        "specialist__first_name",
        "specialist__last_name",
        "requested_by__first_name",
        "requested_by__last_name",
    )
    readonly_fields = tuple(
        field.name for field in Conversation._meta.concrete_fields
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False