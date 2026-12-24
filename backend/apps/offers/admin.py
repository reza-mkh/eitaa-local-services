from django.contrib import admin

from .models import Offer


@admin.register(Offer)
class OfferAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "service_request",
        "specialist",
        "amount",
        "status",
        "created_at",
        "updated_at",
    )
    list_filter = ("status", "created_at")
    search_fields = (
        "id",
        "service_request__title",
        "specialist__first_name",
        "specialist__last_name",
        "specialist__eitaa_username",
    )
    readonly_fields = tuple(
        field.name for field in Offer._meta.concrete_fields
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False