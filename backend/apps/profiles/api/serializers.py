from django.db import transaction
from rest_framework import serializers

from apps.catalog.models import Specialty
from apps.locations.models import (
    Country,
    Province,
    County,
    City,
    Neighborhood,
)
from apps.profiles.models import (
    SpecialistProfile,
    SpecialistSpecialty,
    SpecialistServiceArea,
)
from apps.profiles.services import _get_location_path, _locations_overlap


LOCATION_MODELS = {
    "country": Country,
    "province": Province,
    "county": County,
    "city": City,
    "neighborhood": Neighborhood,
}


class SpecialistSpecialtyReadSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(source="specialty.id", read_only=True)
    name = serializers.CharField(source="specialty.name", read_only=True)
    slug = serializers.CharField(source="specialty.slug", read_only=True)

    class Meta:
        model = SpecialistSpecialty
        fields = ["id", "name", "slug"]


class SpecialistServiceAreaReadSerializer(serializers.ModelSerializer):
    location_name = serializers.SerializerMethodField()

    class Meta:
        model = SpecialistServiceArea
        fields = ["id", "location_type", "location_id", "location_name"]

    def get_location_name(self, obj):
        model = LOCATION_MODELS[obj.location_type]
        return model.objects.filter(pk=obj.location_id).values_list(
            "name", flat=True
        ).first()


class SpecialistServiceAreaInputSerializer(serializers.Serializer):
    location_type = serializers.ChoiceField(
        choices=SpecialistServiceArea.LocationType.choices
    )
    location_id = serializers.UUIDField()

    def validate(self, attrs):
        path = _get_location_path(
            attrs["location_type"],
            attrs["location_id"],
        )

        if path is None:
            raise serializers.ValidationError(
                "The selected location does not exist or is inactive."
            )

        attrs["_path"] = path
        return attrs


class SpecialistProfileReadSerializer(serializers.ModelSerializer):
    specialties = SpecialistSpecialtyReadSerializer(
        many=True,
        read_only=True,
    )
    service_areas = SpecialistServiceAreaReadSerializer(
        many=True,
        read_only=True,
    )

    class Meta:
        model = SpecialistProfile
        fields = [
            "work_experience",
            "is_accepting_requests",
            "accept_out_of_area_requests",
            "specialties",
            "service_areas",
            "created_at",
            "updated_at",
        ]


class SpecialistProfileWriteSerializer(serializers.Serializer):
    work_experience = serializers.CharField(
        required=False,
        allow_blank=True,
    )
    is_accepting_requests = serializers.BooleanField(required=False)
    accept_out_of_area_requests = serializers.BooleanField(required=False)

    specialty_ids = serializers.ListField(
        child=serializers.UUIDField(),
        required=False,
        allow_empty=False,
    )

    service_areas = SpecialistServiceAreaInputSerializer(
        many=True,
        required=False,
        allow_empty=True,
    )

    def validate_specialty_ids(self, specialty_ids):
        if len(specialty_ids) != len(set(specialty_ids)):
            raise serializers.ValidationError(
                "Duplicate specialties are not allowed."
            )

        active_ids = set(
            Specialty.objects.filter(
                id__in=specialty_ids,
                is_active=True,
            ).values_list("id", flat=True)
        )

        if active_ids != set(specialty_ids):
            raise serializers.ValidationError(
                "One or more specialties do not exist or are inactive."
            )

        return specialty_ids

    def validate_service_areas(self, service_areas):
        paths = [area["_path"] for area in service_areas]

        for index, first_path in enumerate(paths):
            for second_path in paths[index + 1:]:
                if _locations_overlap(first_path, second_path):
                    raise serializers.ValidationError(
                        "Overlapping service areas are not allowed."
                    )

        return service_areas

    def validate(self, attrs):
        instance = self.instance

        specialty_ids = attrs.get("specialty_ids")
        service_areas = attrs.get("service_areas")

        if instance is None:
            if specialty_ids is None:
                raise serializers.ValidationError({
                    "specialty_ids": "At least one specialty is required."
                })

            if service_areas is None:
                raise serializers.ValidationError({
                    "service_areas": "This field is required."
                })

        current_out_of_area = (
            instance.accept_out_of_area_requests
            if instance else False
        )
        out_of_area = attrs.get(
            "accept_out_of_area_requests",
            current_out_of_area,
        )

        current_areas_exist = (
            instance.service_areas.exists()
            if instance else False
        )

        if (
            service_areas == []
            and not out_of_area
        ):
            raise serializers.ValidationError({
                "service_areas": (
                    "At least one service area is required "
                    "unless out-of-area requests are accepted."
                )
            })

        if (
            service_areas is None
            and not current_areas_exist
            and not out_of_area
        ):
            raise serializers.ValidationError({
                "service_areas": (
                    "At least one service area is required "
                    "unless out-of-area requests are accepted."
                )
            })

        return attrs

    @transaction.atomic
    def create(self, validated_data):
        specialty_ids = validated_data.pop("specialty_ids")
        service_areas = validated_data.pop("service_areas")

        profile = SpecialistProfile.objects.create(
            user=self.context["request"].user,
            **validated_data,
        )

        self._replace_specialties(profile, specialty_ids)
        self._replace_service_areas(profile, service_areas)

        return profile

    @transaction.atomic
    def update(self, instance, validated_data):
        specialty_ids = validated_data.pop("specialty_ids", None)
        service_areas = validated_data.pop("service_areas", None)

        for field, value in validated_data.items():
            setattr(instance, field, value)

        instance.save()

        if specialty_ids is not None:
            self._replace_specialties(instance, specialty_ids)

        if service_areas is not None:
            self._replace_service_areas(instance, service_areas)

        return instance

    @staticmethod
    def _replace_specialties(profile, specialty_ids):
        profile.specialties.all().delete()

        SpecialistSpecialty.objects.bulk_create([
            SpecialistSpecialty(
                profile=profile,
                specialty_id=specialty_id,
            )
            for specialty_id in specialty_ids
        ])

    @staticmethod
    def _replace_service_areas(profile, service_areas):
        profile.service_areas.all().delete()

        SpecialistServiceArea.objects.bulk_create([
            SpecialistServiceArea(
                profile=profile,
                location_type=area["location_type"],
                location_id=area["location_id"],
            )
            for area in service_areas
        ])