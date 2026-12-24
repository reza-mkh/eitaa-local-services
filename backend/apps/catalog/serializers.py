from rest_framework import serializers

from apps.catalog.models import (
    Category,
    Service,
    Specialty,
)


class SpecialtyReadSerializer(serializers.ModelSerializer):
    class Meta:
        model = Specialty
        fields = [
            "id",
            "name",
            "slug",
            "description",
        ]


class ServiceReadSerializer(serializers.ModelSerializer):
    specialties = SpecialtyReadSerializer(
        many=True,
        read_only=True,
    )

    class Meta:
        model = Service
        fields = [
            "id",
            "name",
            "slug",
            "description",
            "specialties",
        ]


class CategoryReadSerializer(serializers.ModelSerializer):
    services = ServiceReadSerializer(
        many=True,
        read_only=True,
    )

    class Meta:
        model = Category
        fields = [
            "id",
            "name",
            "slug",
            "description",
            "services",
        ]