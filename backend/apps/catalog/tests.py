from django.db import IntegrityError, transaction
from django.test import TestCase

from apps.catalog.models import (
    Category,
    Service,
    ServiceSpecialty,
    Specialty,
)
from django.urls import reverse
from rest_framework.test import APIClient

class CatalogModelTests(TestCase):
    def setUp(self):
        self.category = Category.objects.create(
            name="خدمات منزل",
            slug="home-services",
        )
        self.service = Service.objects.create(
            category=self.category,
            name="تعمیر لوازم خانگی",
            slug="appliance-repair",
        )
        self.specialty = Specialty.objects.create(
            name="تعمیرکار لوازم خانگی",
            slug="appliance-technician",
        )

    def test_service_can_have_multiple_specialties(self):
        second_specialty = Specialty.objects.create(
            name="تعمیرکار یخچال",
            slug="refrigerator-technician",
        )

        self.service.specialties.add(
            self.specialty,
            second_specialty,
        )

        self.assertEqual(self.service.specialties.count(), 2)
        self.assertIn(self.service, self.specialty.services.all())
        self.assertIn(self.service, second_specialty.services.all())

    def test_specialty_can_be_related_to_multiple_services(self):
        second_service = Service.objects.create(
            category=self.category,
            name="تعمیر ماشین لباسشویی",
            slug="washing-machine-repair",
        )

        self.service.specialties.add(self.specialty)
        second_service.specialties.add(self.specialty)

        self.assertEqual(self.specialty.services.count(), 2)

    def test_duplicate_service_specialty_relation_is_rejected(self):
        ServiceSpecialty.objects.create(
            service=self.service,
            specialty=self.specialty,
        )

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                ServiceSpecialty.objects.create(
                    service=self.service,
                    specialty=self.specialty,
                )

class CatalogAPITests(TestCase):
    def setUp(self):
        self.client = APIClient()

        self.category = Category.objects.create(
            name="خدمات منزل",
            slug="home-services",
        )
        self.service = Service.objects.create(
            category=self.category,
            name="تعمیر لوازم خانگی",
            slug="appliance-repair",
        )
        self.specialty = Specialty.objects.create(
            name="تعمیرکار لوازم خانگی",
            slug="appliance-technician",
        )
        self.service.specialties.add(self.specialty)

    def test_category_list_returns_active_categories_with_services_and_specialties(self):
        response = self.client.get(
            reverse("catalog:category-list")
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)

        category_data = response.data[0]
        self.assertEqual(category_data["id"], str(self.category.id))
        self.assertEqual(len(category_data["services"]), 1)

        service_data = category_data["services"][0]
        self.assertEqual(service_data["id"], str(self.service.id))
        self.assertEqual(len(service_data["specialties"]), 1)
        self.assertEqual(
            service_data["specialties"][0]["id"],
            str(self.specialty.id),
        )

    def test_category_list_excludes_inactive_categories(self):
        Category.objects.create(
            name="خدمات خودرو",
            slug="car-services",
            is_active=False,
        )

        response = self.client.get(
            reverse("catalog:category-list")
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)

        returned_ids = {
            item["id"] for item in response.data
        }
        self.assertEqual(returned_ids, {str(self.category.id)})

    def test_category_list_excludes_inactive_services(self):
        Service.objects.create(
            category=self.category,
            name="تعمیر کولر",
            slug="air-conditioner-repair",
            is_active=False,
        )

        response = self.client.get(
            reverse("catalog:category-list")
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data[0]["services"]), 1)
        self.assertEqual(
            response.data[0]["services"][0]["id"],
            str(self.service.id),
        )

    def test_category_list_excludes_inactive_specialties(self):
        inactive_specialty = Specialty.objects.create(
            name="تعمیرکار کولر",
            slug="air-conditioner-technician",
            is_active=False,
        )
        self.service.specialties.add(inactive_specialty)

        response = self.client.get(
            reverse("catalog:category-list")
        )

        self.assertEqual(response.status_code, 200)

        specialties = response.data[0]["services"][0]["specialties"]
        self.assertEqual(len(specialties), 1)
        self.assertEqual(
            specialties[0]["id"],
            str(self.specialty.id),
        )

    def test_category_service_list_returns_active_services(self):
        response = self.client.get(
            reverse(
                "catalog:category-service-list",
                kwargs={"category_id": self.category.id},
            )
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(
            response.data[0]["id"],
            str(self.service.id),
        )

    def test_category_service_list_returns_404_for_inactive_category(self):
        inactive_category = Category.objects.create(
            name="خدمات خودرو",
            slug="inactive-car-services",
            is_active=False,
        )

        response = self.client.get(
            reverse(
                "catalog:category-service-list",
                kwargs={"category_id": inactive_category.id},
            )
        )

        self.assertEqual(response.status_code, 404)

    def test_category_service_list_returns_404_for_unknown_category(self):
        import uuid

        response = self.client.get(
            reverse(
                "catalog:category-service-list",
                kwargs={"category_id": uuid.uuid4()},
            )
        )

        self.assertEqual(response.status_code, 404)

    def test_service_specialty_list_returns_active_specialties(self):
        response = self.client.get(
            reverse(
                "catalog:service-specialty-list",
                kwargs={"service_id": self.service.id},
            )
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(
            response.data[0]["id"],
            str(self.specialty.id),
        )

    def test_service_specialty_list_returns_404_for_inactive_service(self):
        inactive_service = Service.objects.create(
            category=self.category,
            name="تعمیر کولر",
            slug="inactive-air-conditioner-repair",
            is_active=False,
        )

        response = self.client.get(
            reverse(
                "catalog:service-specialty-list",
                kwargs={"service_id": inactive_service.id},
            )
        )

        self.assertEqual(response.status_code, 404)

    def test_service_specialty_list_returns_404_for_inactive_category(self):
        inactive_category = Category.objects.create(
            name="خدمات خودرو",
            slug="inactive-car-services",
            is_active=False,
        )
        inactive_category_service = Service.objects.create(
            category=inactive_category,
            name="تعمیر خودرو",
            slug="inactive-car-repair",
        )

        response = self.client.get(
            reverse(
                "catalog:service-specialty-list",
                kwargs={"service_id": inactive_category_service.id},
            )
        )

        self.assertEqual(response.status_code, 404)