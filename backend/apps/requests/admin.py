from django.contrib import admin

from apps.requests.models import (
    ServiceRequest,
    RequestSpecialty,
    RequestServiceArea,
    RequestStatusHistory,
    RequestEditHistory,
    RequestResolutionHistory,
    RequestSpecialistPermission,
    FinalAgreement,
    RequestImage,
)


class ReadOnlyAdminMixin:
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def get_readonly_fields(self, request, obj=None):
        return tuple(
            field.name
            for field in self.model._meta.concrete_fields
        )


class ReadOnlyInlineMixin:
    extra = 0
    can_delete = False

    def has_add_permission(self, request, obj=None):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def get_readonly_fields(self, request, obj=None):
        return tuple(
            field.name
            for field in self.model._meta.concrete_fields
        )


class RequestSpecialtyInline(ReadOnlyInlineMixin, admin.TabularInline):
    model = RequestSpecialty


class RequestServiceAreaInline(ReadOnlyInlineMixin, admin.TabularInline):
    model = RequestServiceArea


class RequestStatusHistoryInline(ReadOnlyInlineMixin, admin.TabularInline):
    model = RequestStatusHistory


class RequestEditHistoryInline(ReadOnlyInlineMixin, admin.TabularInline):
    model = RequestEditHistory


class RequestResolutionHistoryInline(ReadOnlyInlineMixin, admin.TabularInline):
    model = RequestResolutionHistory


class RequestSpecialistPermissionInline(ReadOnlyInlineMixin, admin.TabularInline):
    model = RequestSpecialistPermission


class FinalAgreementInline(ReadOnlyInlineMixin, admin.TabularInline):
    model = FinalAgreement


class RequestImageInline(ReadOnlyInlineMixin, admin.TabularInline):
    model = RequestImage


@admin.register(ServiceRequest)
class ServiceRequestAdmin(ReadOnlyAdminMixin, admin.ModelAdmin):
    list_display = (
        "title",
        "customer",
        "service",
        "status",
        "assigned_specialist",
        "created_at",
    )
    list_filter = ("status", "service", "created_at")
    search_fields = (
        "title",
        "description",
        "customer__eitaa_user_id",
        "customer__first_name",
        "customer__last_name",
    )
    ordering = ("-created_at",)
    inlines = (
        RequestSpecialtyInline,
        RequestServiceAreaInline,
        RequestStatusHistoryInline,
        RequestEditHistoryInline,
        RequestResolutionHistoryInline,
        RequestSpecialistPermissionInline,
        FinalAgreementInline,
        RequestImageInline,
    )