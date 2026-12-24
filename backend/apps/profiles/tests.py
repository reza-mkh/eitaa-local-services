from django.test import TestCase

from apps.accounts.models import User
from apps.catalog.models import Specialty
from apps.locations.models import Country
from apps.profiles.models import (
    SpecialistProfile,
    SpecialistSpecialty,
    SpecialistServiceArea,
)
import uuid

from apps.accounts.models import UserRole
from apps.catalog.models import Category, Service, ServiceSpecialty
from apps.locations.models import Province, County, City, Neighborhood
from apps.requests.models import (
    ServiceRequest,
    RequestSpecialty,
    RequestServiceArea,
)
from apps.profiles.services import find_matching_specialists
from django.urls import reverse
from rest_framework.test import APIClient

class SpecialistProfileTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            eitaa_user_id="10001",
            first_name="Ali",
            last_name="Ahmadi",
        )
        self.profile = SpecialistProfile.objects.create(
            user=self.user,
            work_experience="Five years of experience",
        )

    def test_specialist_profile_is_created_correctly(self):
        self.assertEqual(self.profile.user, self.user)
        self.assertEqual(
            self.profile.work_experience,
            "Five years of experience",
        )
        self.assertTrue(self.profile.is_accepting_requests)
        self.assertFalse(self.profile.accept_out_of_area_requests)

    def test_user_can_have_only_one_specialist_profile(self):
        with self.assertRaises(Exception):
            SpecialistProfile.objects.create(user=self.user)


class SpecialistSpecialtyTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(eitaa_user_id="10002")
        self.profile = SpecialistProfile.objects.create(user=self.user)

        self.specialty = Specialty.objects.create(
            name="Electrical Repair",
            slug="electrical-repair",
        )

    def test_specialist_can_have_multiple_specialties(self):
        second_specialty = Specialty.objects.create(
            name="Plumbing",
            slug="plumbing",
        )

        SpecialistSpecialty.objects.create(
            profile=self.profile,
            specialty=self.specialty,
        )
        SpecialistSpecialty.objects.create(
            profile=self.profile,
            specialty=second_specialty,
        )

        self.assertEqual(self.profile.specialties.count(), 2)

    def test_duplicate_specialty_for_same_profile_is_rejected(self):
        SpecialistSpecialty.objects.create(
            profile=self.profile,
            specialty=self.specialty,
        )

        with self.assertRaises(Exception):
            SpecialistSpecialty.objects.create(
                profile=self.profile,
                specialty=self.specialty,
            )


class SpecialistServiceAreaTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(eitaa_user_id="10003")
        self.profile = SpecialistProfile.objects.create(user=self.user)

        self.country = Country.objects.create(
            name="Iran",
            code="IR",
        )

    def test_specialist_can_have_service_area(self):
        area = SpecialistServiceArea.objects.create(
            profile=self.profile,
            location_type=SpecialistServiceArea.LocationType.COUNTRY,
            location_id=self.country.id,
        )

        self.assertEqual(area.profile, self.profile)
        self.assertEqual(area.location_type, "country")
        self.assertEqual(area.location_id, self.country.id)

    def test_duplicate_service_area_is_rejected(self):
        SpecialistServiceArea.objects.create(
            profile=self.profile,
            location_type=SpecialistServiceArea.LocationType.COUNTRY,
            location_id=self.country.id,
        )

        with self.assertRaises(Exception):
            SpecialistServiceArea.objects.create(
                profile=self.profile,
                location_type=SpecialistServiceArea.LocationType.COUNTRY,
                location_id=self.country.id,
            )

class SpecialistMatchingTests(TestCase):
    def setUp(self):
        self.customer = User.objects.create_user(
            eitaa_user_id="matching-customer-001",
            first_name="Test",
            last_name="Customer",
        )

        self.category = Category.objects.create(
            name="Matching Services",
            slug="matching-services",
        )

        self.service = Service.objects.create(
            category=self.category,
            name="Matching Service",
            slug="matching-service",
        )

        self.specialty = Specialty.objects.create(
            name="Matching Specialty",
            slug="matching-specialty",
        )

        ServiceSpecialty.objects.create(
            service=self.service,
            specialty=self.specialty,
        )

        self.country = Country.objects.create(
            name="Matching Country",
        )

        self.province = Province.objects.create(
            country=self.country,
            name="Matching Province",
        )

        self.county = County.objects.create(
            province=self.province,
            name="Matching County",
        )

        self.city = City.objects.create(
            county=self.county,
            name="Matching City",
        )

        self.neighborhood = Neighborhood.objects.create(
            city=self.city,
            name="Matching Neighborhood",
        )

        self.second_city = City.objects.create(
            county=self.county,
            name="Second Matching City",
        )

        self.second_neighborhood = Neighborhood.objects.create(
            city=self.second_city,
            name="Second Matching Neighborhood",
        )

        self.service_request = self.create_request()

    def create_request(
        self,
        status=ServiceRequest.Status.ACTIVE,
        specialty=None,
        location_type="city",
        location_id=None,
    ):
        service_request = ServiceRequest.objects.create(
            customer=self.customer,
            service=self.service,
            title="Matching test request",
            description="Test description",
            service_name_snapshot=self.service.name,
            customer_name_snapshot="Test Customer",
            status=status,
            idempotency_key=uuid.uuid4(),
        )

        RequestSpecialty.objects.create(
            service_request=service_request,
            specialty=specialty or self.specialty,
            specialty_name_snapshot=(
                specialty.name if specialty else self.specialty.name
            ),
        )

        RequestServiceArea.objects.create(
            service_request=service_request,
            location_type=location_type,
            location_id=location_id or self.city.id,
            location_name_snapshot="Test Location",
        )

        return service_request

    def create_specialist(
        self,
        eitaa_user_id,
        specialty=None,
        location_type="city",
        location_id=None,
        is_active=True,
        is_accepting_requests=True,
        accept_out_of_area_requests=False,
        add_role=True,
    ):
        user = User.objects.create_user(
            eitaa_user_id=eitaa_user_id,
            is_active=is_active,
        )

        if add_role:
            UserRole.objects.create(
                user=user,
                role=UserRole.Role.SPECIALIST,
            )

        profile = SpecialistProfile.objects.create(
            user=user,
            is_accepting_requests=is_accepting_requests,
            accept_out_of_area_requests=accept_out_of_area_requests,
        )

        SpecialistSpecialty.objects.create(
            profile=profile,
            specialty=specialty or self.specialty,
        )

        if location_id is not None:
            SpecialistServiceArea.objects.create(
                profile=profile,
                location_type=location_type,
                location_id=location_id,
            )

        return profile

    def test_specialist_with_same_specialty_and_location_matches(self):
        profile = self.create_specialist(
            "matching-specialist-001",
            location_type="city",
            location_id=self.city.id,
        )

        matches = find_matching_specialists(self.service_request)

        self.assertIn(profile, matches)

    def test_specialist_parent_location_matches_child_request(self):
        request = self.create_request(
            location_type="neighborhood",
            location_id=self.neighborhood.id,
        )

        profile = self.create_specialist(
            "matching-specialist-002",
            location_type="city",
            location_id=self.city.id,
        )

        matches = find_matching_specialists(request)

        self.assertIn(profile, matches)

    def test_specialist_child_location_matches_parent_request(self):
        profile = self.create_specialist(
            "matching-specialist-003",
            location_type="neighborhood",
            location_id=self.neighborhood.id,
        )

        matches = find_matching_specialists(self.service_request)

        self.assertIn(profile, matches)

    def test_unrelated_locations_do_not_match(self):
        profile = self.create_specialist(
            "matching-specialist-004",
            location_type="city",
            location_id=self.second_city.id,
        )

        matches = find_matching_specialists(self.service_request)

        self.assertNotIn(profile, matches)

    def test_out_of_area_specialist_matches_when_enabled(self):
        profile = self.create_specialist(
            "matching-specialist-005",
            location_type="city",
            location_id=self.second_city.id,
            accept_out_of_area_requests=True,
        )

        matches = find_matching_specialists(self.service_request)

        self.assertIn(profile, matches)

    def test_out_of_area_specialist_does_not_match_when_disabled(self):
        profile = self.create_specialist(
            "matching-specialist-006",
            location_type="city",
            location_id=self.second_city.id,
            accept_out_of_area_requests=False,
        )

        matches = find_matching_specialists(self.service_request)

        self.assertNotIn(profile, matches)

    def test_inactive_user_does_not_match(self):
        profile = self.create_specialist(
            "matching-specialist-007",
            is_active=False,
        )

        matches = find_matching_specialists(self.service_request)

        self.assertNotIn(profile, matches)

    def test_specialist_not_accepting_requests_does_not_match(self):
        profile = self.create_specialist(
            "matching-specialist-008",
            is_accepting_requests=False,
        )

        matches = find_matching_specialists(self.service_request)

        self.assertNotIn(profile, matches)

    def test_user_without_specialist_role_does_not_match(self):
        profile = self.create_specialist(
            "matching-specialist-009",
            add_role=False,
        )

        matches = find_matching_specialists(self.service_request)

        self.assertNotIn(profile, matches)

    def test_specialist_without_matching_specialty_does_not_match(self):
        other_specialty = Specialty.objects.create(
            name="Other Matching Specialty",
            slug="other-matching-specialty",
        )

        profile = self.create_specialist(
            "matching-specialist-010",
            specialty=other_specialty,
        )

        matches = find_matching_specialists(self.service_request)

        self.assertNotIn(profile, matches)

    def test_specialist_with_inactive_location_does_not_match(self):
        self.city.is_active = False
        self.city.save(update_fields=["is_active"])

        profile = self.create_specialist(
            "matching-specialist-011",
            location_type="neighborhood",
            location_id=self.neighborhood.id,
        )

        matches = find_matching_specialists(self.service_request)

        self.assertNotIn(profile, matches)

    def test_specialist_with_inactive_parent_location_does_not_match(self):
        self.province.is_active = False
        self.province.save(update_fields=["is_active"])

        profile = self.create_specialist(
            "matching-specialist-012",
            location_type="city",
            location_id=self.city.id,
        )

        matches = find_matching_specialists(self.service_request)

        self.assertNotIn(profile, matches)

    def test_non_active_request_returns_no_matches(self):
        profile = self.create_specialist(
            "matching-specialist-013",
        )

        self.service_request.status = ServiceRequest.Status.COMPLETED
        self.service_request.save(update_fields=["status"])

        matches = find_matching_specialists(self.service_request)

        self.assertEqual(list(matches), [])

    def test_specialist_is_returned_only_once_for_multiple_matching_specialties(self):
        second_specialty = Specialty.objects.create(
            name="Second Matching Specialty",
            slug="second-matching-specialty",
        )

        ServiceSpecialty.objects.create(
            service=self.service,
            specialty=second_specialty,
        )

        RequestSpecialty.objects.create(
            service_request=self.service_request,
            specialty=second_specialty,
            specialty_name_snapshot=second_specialty.name,
        )

        profile = self.create_specialist(
            "matching-specialist-014",
            location_type="city",
            location_id=self.city.id,
        )

        SpecialistSpecialty.objects.create(
            profile=profile,
            specialty=second_specialty,
        )

        matches = find_matching_specialists(self.service_request)

        self.assertEqual(
            sum(item.pk == profile.pk for item in matches),
            1,
        )

class SpecialistProfileAPITests(TestCase):
    def setUp(self):
        self.client = APIClient()

        self.user = User.objects.create_user(
            eitaa_user_id="profile-api-specialist",
            first_name="Ali",
            last_name="Ahmadi",
        )
        UserRole.objects.create(
            user=self.user,
            role=UserRole.Role.SPECIALIST,
        )

        self.customer = User.objects.create_user(
            eitaa_user_id="profile-api-customer",
        )
        UserRole.objects.create(
            user=self.customer,
            role=UserRole.Role.CUSTOMER,
        )

        self.specialty = Specialty.objects.create(
            name="Electrical Repair API",
            slug="electrical-repair-api",
        )

        self.country = Country.objects.create(
            name="Iran API",
            code="IR-API",
        )

        self.province = Province.objects.create(
            country=self.country,
            name="Tehran API",
        )

        self.city = City.objects.create(
            county=County.objects.create(
                province=self.province,
                name="Tehran County API",
            ),
            name="Tehran City API",
        )

        self.url = reverse("profiles:my-profile")

    def authenticate(self, user=None):
        self.client.force_authenticate(
            user=user or self.user
        )

    def valid_profile_data(self):
        return {
            "work_experience": "Five years of experience",
            "is_accepting_requests": True,
            "accept_out_of_area_requests": False,
            "specialty_ids": [str(self.specialty.id)],
            "service_areas": [
                {
                    "location_type": "city",
                    "location_id": str(self.city.id),
                }
            ],
        }

    def test_anonymous_user_cannot_access_profile(self):
        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 403)

    def test_user_without_specialist_role_cannot_manage_profile(self):
        self.authenticate(self.customer)

        response = self.client.put(
            self.url,
            self.valid_profile_data(),
            format="json",
        )

        self.assertEqual(response.status_code, 403)

    def test_specialist_can_create_profile(self):
        self.authenticate()

        response = self.client.put(
            self.url,
            self.valid_profile_data(),
            format="json",
        )

        self.assertEqual(response.status_code, 201)

        profile = SpecialistProfile.objects.get(user=self.user)

        self.assertEqual(
            profile.work_experience,
            "Five years of experience",
        )
        self.assertEqual(profile.specialties.count(), 1)
        self.assertEqual(profile.service_areas.count(), 1)

    def test_specialist_can_retrieve_own_profile(self):
        self.authenticate()

        self.client.put(
            self.url,
            self.valid_profile_data(),
            format="json",
        )

        response = self.client.get(self.url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.data["work_experience"],
            "Five years of experience",
        )
        self.assertEqual(len(response.data["specialties"]), 1)
        self.assertEqual(len(response.data["service_areas"]), 1)
        self.assertEqual(
            response.data["specialties"][0]["id"],
            str(self.specialty.id),
        )

    def test_specialist_can_update_profile(self):
        self.authenticate()

        self.client.put(
            self.url,
            self.valid_profile_data(),
            format="json",
        )

        response = self.client.put(
            self.url,
            {
                "work_experience": "Ten years of experience",
                "is_accepting_requests": False,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200)

        profile = SpecialistProfile.objects.get(user=self.user)

        self.assertEqual(
            profile.work_experience,
            "Ten years of experience",
        )
        self.assertFalse(profile.is_accepting_requests)
        self.assertEqual(profile.specialties.count(), 1)
        self.assertEqual(profile.service_areas.count(), 1)

    def test_inactive_specialty_is_rejected(self):
        self.authenticate()

        inactive_specialty = Specialty.objects.create(
            name="Inactive API Specialty",
            slug="inactive-api-specialty",
            is_active=False,
        )

        data = self.valid_profile_data()
        data["specialty_ids"] = [str(inactive_specialty.id)]

        response = self.client.put(
            self.url,
            data,
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertFalse(
            SpecialistProfile.objects.filter(user=self.user).exists()
        )

    def test_nonexistent_specialty_is_rejected(self):
        self.authenticate()

        data = self.valid_profile_data()
        data["specialty_ids"] = [str(uuid.uuid4())]

        response = self.client.put(
            self.url,
            data,
            format="json",
        )

        self.assertEqual(response.status_code, 400)

    def test_inactive_location_is_rejected(self):
        self.authenticate()

        self.city.is_active = False
        self.city.save(update_fields=["is_active"])

        response = self.client.put(
            self.url,
            self.valid_profile_data(),
            format="json",
        )

        self.assertEqual(response.status_code, 400)

    def test_overlapping_service_areas_are_rejected(self):
        self.authenticate()

        data = self.valid_profile_data()
        data["service_areas"] = [
            {
                "location_type": "province",
                "location_id": str(self.province.id),
            },
            {
                "location_type": "city",
                "location_id": str(self.city.id),
            },
        ]

        response = self.client.put(
            self.url,
            data,
            format="json",
        )

        self.assertEqual(response.status_code, 400)

    def test_duplicate_specialties_are_rejected(self):
        self.authenticate()

        data = self.valid_profile_data()
        data["specialty_ids"] = [
            str(self.specialty.id),
            str(self.specialty.id),
        ]

        response = self.client.put(
            self.url,
            data,
            format="json",
        )

        self.assertEqual(response.status_code, 400)

    def test_specialist_can_accept_out_of_area_requests_without_service_areas(self):
        self.authenticate()

        data = self.valid_profile_data()
        data["accept_out_of_area_requests"] = True
        data["service_areas"] = []

        response = self.client.put(
            self.url,
            data,
            format="json",
        )

        self.assertEqual(response.status_code, 201)

        profile = SpecialistProfile.objects.get(user=self.user)

        self.assertTrue(profile.accept_out_of_area_requests)
        self.assertEqual(profile.service_areas.count(), 0)