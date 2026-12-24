from django.contrib import admin

from apps.profiles.models import (
    SpecialistProfile,
    SpecialistSpecialty,
    SpecialistServiceArea,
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


class SpecialistSpecialtyInline(ReadOnlyInlineMixin, admin.TabularInline):
    model = SpecialistSpecialty


class SpecialistServiceAreaInline(ReadOnlyInlineMixin, admin.TabularInline):
    model = SpecialistServiceArea


@admin.register(SpecialistProfile)
class SpecialistProfileAdmin(admin.ModelAdmin):
    list_display = (
        "user",
        "is_accepting_requests",
        "accept_out_of_area_requests",
        "created_at",
    )
    list_filter = (
        "is_accepting_requests",
        "accept_out_of_area_requests",
    )
    search_fields = (
        "user__eitaa_user_id",
        "user__first_name",
        "user__last_name",
    )
    readonly_fields = tuple(
        field.name
        for field in SpecialistProfile._meta.concrete_fields
    )
    inlines = (
        SpecialistSpecialtyInline,
        SpecialistServiceAreaInline,
    )

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False