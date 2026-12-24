from apps.accounts.models import UserRole
from apps.locations.models import (
    Country,
    Province,
    County,
    City,
    Neighborhood,
)
from apps.profiles.models import SpecialistProfile
from apps.requests.models import ServiceRequest


LOCATION_MODELS = {
    "country": Country,
    "province": Province,
    "county": County,
    "city": City,
    "neighborhood": Neighborhood,
}


def _get_location_path(location_type, location_id):
    model = LOCATION_MODELS.get(location_type)

    if model is None:
        return None

    try:
        location = model.objects.get(pk=location_id)
    except model.DoesNotExist:
        return None

    if not location.is_active:
        return None

    if location_type == "country":
        return [("country", location.id)]

    if location_type == "province":
        if not location.country.is_active:
            return None

        return [
            ("country", location.country_id),
            ("province", location.id),
        ]

    if location_type == "county":
        if (
            not location.province.is_active
            or not location.province.country.is_active
        ):
            return None

        return [
            ("country", location.province.country_id),
            ("province", location.province_id),
            ("county", location.id),
        ]

    if location_type == "city":
        province = location.county.province

        if (
            not location.county.is_active
            or not province.is_active
            or not province.country.is_active
        ):
            return None

        return [
            ("country", province.country_id),
            ("province", province.id),
            ("county", location.county_id),
            ("city", location.id),
        ]

    city = location.city
    county = city.county
    province = county.province

    if (
        not city.is_active
        or not county.is_active
        or not province.is_active
        or not province.country.is_active
    ):
        return None

    return [
        ("country", province.country_id),
        ("province", province.id),
        ("county", county.id),
        ("city", city.id),
        ("neighborhood", location.id),
    ]


def _locations_overlap(first_path, second_path):
    if not first_path or not second_path:
        return False

    shortest_length = min(len(first_path), len(second_path))

    return (
        first_path[:shortest_length]
        == second_path[:shortest_length]
    )


def _has_matching_service_area(service_request, profile):
    request_areas = service_request.service_areas.all()
    specialist_areas = profile.service_areas.all()

    if not request_areas.exists() or not specialist_areas.exists():
        return False

    request_paths = [
        _get_location_path(area.location_type, area.location_id)
        for area in request_areas
    ]

    specialist_paths = [
        _get_location_path(area.location_type, area.location_id)
        for area in specialist_areas
    ]

    for request_path in request_paths:
        for specialist_path in specialist_paths:
            if _locations_overlap(request_path, specialist_path):
                return True

    return False


def find_matching_specialists(service_request):
    if not isinstance(service_request, ServiceRequest):
        raise TypeError("A valid ServiceRequest instance is required.")

    if service_request.status != ServiceRequest.Status.ACTIVE:
        return SpecialistProfile.objects.none()

    request_specialty_ids = service_request.specialties.values_list(
        "specialty_id",
        flat=True,
    )

    if not request_specialty_ids.exists():
        return SpecialistProfile.objects.none()

    profiles = (
        SpecialistProfile.objects.filter(
            user__is_active=True,
            user__roles__role=UserRole.Role.SPECIALIST,
            is_accepting_requests=True,
            specialties__specialty_id__in=request_specialty_ids,
        )
        .select_related("user")
        .prefetch_related("service_areas", "specialties")
        .distinct()
    )

    matching_profiles = []

    for profile in profiles:
        if profile.accept_out_of_area_requests:
            matching_profiles.append(profile)
            continue

        if _has_matching_service_area(service_request, profile):
            matching_profiles.append(profile)

    return matching_profiles