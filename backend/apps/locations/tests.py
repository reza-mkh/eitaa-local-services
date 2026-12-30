from django.test import TestCase

from apps.locations.models import (
    Country,
    Province,
    County,
    City,
    Neighborhood,
)
from rest_framework import status
from rest_framework.test import APITestCase

from django.urls import reverse

class LocationHierarchyTests(TestCase):
    def setUp(self):
        self.country = Country.objects.create(
            name="Iran",
            code="IR",
        )
        self.province = Province.objects.create(
            country=self.country,
            name="Fars",
            code="FAR",
        )
        self.county = County.objects.create(
            province=self.province,
            name="Shiraz",
            code="SHI",
        )
        self.city = City.objects.create(
            county=self.county,
            name="Shiraz City",
            code="TEST-CITY-001",
            source_id=900001,
            type=City.Type.CITY,
        )
        self.neighborhood = Neighborhood.objects.create(
            city=self.city,
            name="Maali Abad",
            code="MA",
        )

    def test_location_hierarchy_is_created_correctly(self):
        self.assertEqual(self.province.country, self.country)
        self.assertEqual(self.county.province, self.province)
        self.assertEqual(self.city.county, self.county)
        self.assertEqual(self.neighborhood.city, self.city)

    def test_location_names_are_displayed_correctly(self):
        self.assertEqual(str(self.country), "Iran")
        self.assertEqual(str(self.province), "Fars - Iran")
        self.assertEqual(str(self.county), "Shiraz - Fars")
        self.assertEqual(str(self.city), "Shiraz City - Shiraz")
        self.assertEqual(str(self.neighborhood), "Maali Abad - Shiraz City")

    def test_duplicate_city_names_in_same_county_are_allowed(self):
        first_city = City.objects.create(
            county=self.county,
            name="Aliabad",
            code="TEST-CITY-004",
            source_id=900004,
            type=City.Type.CITY,
        )

        second_city = City.objects.create(
            county=self.county,
            name="Aliabad",
            code="TEST-VILLAGE-005",
            source_id=900005,
            type=City.Type.VILLAGE,
        )

        self.assertEqual(first_city.name, second_city.name)
        self.assertNotEqual(first_city.id, second_city.id)
        self.assertNotEqual(first_city.type, second_city.type)

class LocationAPITests(APITestCase):
    def setUp(self):
        self.country = Country.objects.create(
            name="Iran",
            code="IR",
        )
        self.province = Province.objects.create(
            country=self.country,
            name="Fars",
            code="FAR",
        )
        self.county = County.objects.create(
            province=self.province,
            name="Shiraz",
            code="SHI",
        )
        self.city = City.objects.create(
            county=self.county,
            name="Shiraz City",
            code="TEST-CITY-002",
            source_id=900002,
            type=City.Type.CITY,
            display_name="Shiraz City",
        )
        self.neighborhood = Neighborhood.objects.create(
            city=self.city,
            name="Maali Abad",
            code="MA",
        )

    def test_countries_endpoint(self):
        response = self.client.get(
            reverse("locations:country-list")
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]["name"], "Iran")

    def test_provinces_endpoint(self):
        response = self.client.get(
            reverse("locations:province-list"),
            {"country_id": str(self.country.id)},
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]["name"], "Fars")

    def test_counties_endpoint(self):
        response = self.client.get(
            reverse("locations:county-list"),
            {"province_id": str(self.province.id)},
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]["name"], "Shiraz")


    def test_cities_endpoint_requires_search_term(self):
        response = self.client.get(
            reverse("locations:city-list"),
            {"county_id": str(self.county.id)},
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data, [])

    def test_cities_endpoint_searches_display_name(self):
        City.objects.create(
            county=self.county,
            name="Aliabad",
            display_name="علی‌آباد (دهستان مرکزی)",
            code="TEST-CITY-006",
            source_id=900006,
            type=City.Type.VILLAGE,
        )

        response = self.client.get(
            reverse("locations:city-list"),
            {
                "county_id": str(self.county.id),
                "search": "علی‌آباد",
            },
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(
            response.data[0]["display_name"],
            "علی‌آباد (دهستان مرکزی)",
        )
        self.assertEqual(
            response.data[0]["name"],
            "Aliabad",
        )


    def test_neighborhoods_endpoint(self):
        response = self.client.get(
            reverse("locations:neighborhood-list"),
            {"city_id": str(self.city.id)},
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]["name"], "Maali Abad")

    def test_parent_id_is_required(self):
        endpoints = [
            "locations:province-list",
            "locations:county-list",
            "locations:city-list",
            "locations:neighborhood-list",
        ]

        for endpoint in endpoints:
            with self.subTest(endpoint=endpoint):
                response = self.client.get(reverse(endpoint))

                self.assertEqual(
                    response.status_code,
                    status.HTTP_400_BAD_REQUEST,
                )

    def test_invalid_parent_id_is_rejected(self):
        response = self.client.get(
            reverse("locations:province-list"),
            {"country_id": "invalid-uuid"},
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_inactive_locations_are_not_returned(self):
        inactive_country = Country.objects.create(
            name="Inactive Country",
            is_active=False,
        )

        inactive_province = Province.objects.create(
            country=inactive_country,
            name="Inactive Province",
            is_active=True,
        )

        inactive_county = County.objects.create(
            province=inactive_province,
            name="Inactive County",
            is_active=True,
        )

        inactive_city = City.objects.create(
            county=inactive_county,
            name="Inactive City",
            code="TEST-CITY-003",
            source_id=900003,
            type=City.Type.CITY,
            is_active=True,
        )

        Neighborhood.objects.create(
            city=inactive_city,
            name="Inactive Neighborhood",
            is_active=True,
        )

        response = self.client.get(
            reverse("locations:country-list")
        )
        self.assertEqual(len(response.data), 1)

        response = self.client.get(
            reverse("locations:province-list"),
            {"country_id": str(inactive_country.id)},
        )
        self.assertEqual(len(response.data), 0)

        response = self.client.get(
            reverse("locations:county-list"),
            {"province_id": str(inactive_province.id)},
        )
        self.assertEqual(len(response.data), 0)

        response = self.client.get(
            reverse("locations:city-list"),
            {"county_id": str(inactive_county.id)},
        )
        self.assertEqual(len(response.data), 0)

        response = self.client.get(
            reverse("locations:neighborhood-list"),
            {"city_id": str(inactive_city.id)},
        )
        self.assertEqual(len(response.data), 0)