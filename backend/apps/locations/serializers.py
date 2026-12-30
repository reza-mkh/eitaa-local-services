from rest_framework import serializers

from apps.locations.models import (
    Country,
    Province,
    County,
    City,
    Neighborhood,
)


class LocationSerializer(serializers.ModelSerializer):
    class Meta:
        fields = ("id", "name", "code")


class CountrySerializer(LocationSerializer):
    class Meta(LocationSerializer.Meta):
        model = Country


class ProvinceSerializer(LocationSerializer):
    class Meta(LocationSerializer.Meta):
        model = Province


class CountySerializer(LocationSerializer):
    class Meta(LocationSerializer.Meta):
        model = County


class CitySerializer(LocationSerializer):
    class Meta(LocationSerializer.Meta):
        model = City
        fields = (
            "id",
            "name",
            "display_name",
            "code",
            "type",
        )


class NeighborhoodSerializer(LocationSerializer):
    class Meta(LocationSerializer.Meta):
        model = Neighborhood