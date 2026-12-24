from django.contrib import admin

from apps.catalog.models import (
    Category,
    Service,
    ServiceSpecialty,
    Specialty,
)

@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "slug",
        "is_active",
        "display_order",
        "created_at",
    )
    list_filter = ("is_active",)
    search_fields = ("name", "slug")
    ordering = ("display_order", "name")
    readonly_fields = ("id", "created_at", "updated_at")

class ServiceSpecialtyInline(admin.TabularInline):
    model = ServiceSpecialty
    extra = 1

@admin.register(Service)
class ServiceAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "category",
        "slug",
        "is_active",
        "display_order",
        "created_at",
    )
    list_filter = ("is_active", "category")
    search_fields = ("name", "slug", "category__name")
    ordering = ("category", "display_order", "name")
    readonly_fields = ("id", "created_at", "updated_at")
    inlines = (ServiceSpecialtyInline,)

@admin.register(Specialty)
class SpecialtyAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "slug",
        "is_active",
        "display_order",
        "created_at",
    )
    list_filter = ("is_active",)
    search_fields = ("name", "slug")
    ordering = ("display_order", "name")
    readonly_fields = ("id", "created_at", "updated_at")