from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .models import User, UserRole


class SuperuserOnlyAdminMixin:
    def has_module_permission(self, request):
        return request.user.is_superuser

    def has_view_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_add_permission(self, request):
        return request.user.is_superuser

    def has_change_permission(self, request, obj=None):
        return request.user.is_superuser

    def has_delete_permission(self, request, obj=None):
        return request.user.is_superuser


@admin.register(User)
class UserAdmin(SuperuserOnlyAdminMixin, BaseUserAdmin):
    ordering = ("eitaa_user_id",)

    list_display = (
        "eitaa_user_id",
        "eitaa_username",
        "first_name",
        "last_name",
        "is_active",
        "is_staff",
        "date_joined",
    )

    search_fields = (
        "eitaa_user_id",
        "eitaa_username",
        "first_name",
        "last_name",
    )

    readonly_fields = (
        "date_joined",
        "updated_at",
        "last_login",
    )

    fieldsets = (
        (None, {"fields": ("eitaa_user_id", "password")}),
        (
            "Personal information",
            {"fields": ("eitaa_username", "first_name", "last_name")},
        ),
        (
            "Permissions",
            {
                "fields": (
                    "is_active",
                    "is_staff",
                    "is_superuser",
                    "groups",
                    "user_permissions",
                )
            },
        ),
        (
            "Important dates",
            {"fields": ("last_login", "date_joined", "updated_at")},
        ),
    )

    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": ("eitaa_user_id", "password1", "password2"),
            },
        ),
    )


@admin.register(UserRole)
class UserRoleAdmin(SuperuserOnlyAdminMixin, admin.ModelAdmin):
    list_display = ("user", "role", "created_at")
    list_filter = ("role",)
    search_fields = (
        "user__eitaa_user_id",
        "user__first_name",
        "user__last_name",
    )
    readonly_fields = ("created_at",)