from django.contrib import admin
from apps.locations.models import (
    Country,
    Province,
    County,
    City,
    Neighborhood,
)


@admin.register(Country)
class CountryAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "code",
        "is_active",
        "display_order",
        "created_at",
    )
    list_filter = ("is_active",)
    search_fields = ("name", "code")
    ordering = ("display_order", "name")
    readonly_fields = ("id", "created_at", "updated_at")

@admin.register(Province)
class ProvinceAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "country",
        "code",
        "is_active",
        "display_order",
        "created_at",
    )
    list_filter = ("is_active", "country")
    search_fields = ("name", "code", "country__name")
    ordering = ("country", "display_order", "name")
    readonly_fields = ("id", "created_at", "updated_at")

@admin.register(County)
class CountyAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "province",
        "code",
        "is_active",
        "display_order",
        "created_at",
    )
    list_filter = ("is_active", "province")
    search_fields = ("name", "code", "province__name")
    ordering = ("province", "display_order", "name")
    readonly_fields = ("id", "created_at", "updated_at")

@admin.register(City)
class CityAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "county",
        "code",
        "is_active",
        "display_order",
        "created_at",
    )
    list_filter = ("is_active", "county")
    search_fields = ("name", "code", "county__name")
    ordering = ("county", "display_order", "name")
    readonly_fields = ("id", "created_at", "updated_at")

@admin.register(Neighborhood)
class NeighborhoodAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "city",
        "code",
        "is_active",
        "display_order",
        "created_at",
    )
    list_filter = ("is_active", "city")
    search_fields = ("name", "code", "city__name")
    ordering = ("city", "display_order", "name")
    readonly_fields = ("id", "created_at", "updated_at")