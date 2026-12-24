import uuid
from decimal import Decimal

from django.db import IntegrityError, transaction
from django.test import TestCase

from apps.accounts.models import User
from apps.catalog.models import Category, Service
from apps.requests.models import ServiceRequest
from apps.offers.models import Offer
from types import SimpleNamespace
from unittest.mock import patch
from apps.conversations.models import Conversation
from django.urls import reverse
from rest_framework.test import APIClient, APITestCase

from apps.accounts.models import UserRole
from apps.notifications.models import Notification

class OfferModelTests(TestCase):
    def setUp(self):
        self.customer = User.objects.create_user(
            eitaa_user_id="offer-customer",
        )
        self.specialist = User.objects.create_user(
            eitaa_user_id="offer-specialist",
        )
        self.other_specialist = User.objects.create_user(
            eitaa_user_id="offer-other-specialist",
        )

        category = Category.objects.create(
            name="Offer Services",
            slug="offer-services",
        )
        service = Service.objects.create(
            category=category,
            name="Offer Service",
            slug="offer-service",
        )

        self.service_request = ServiceRequest.objects.create(
            customer=self.customer,
            service=service,
            title="Test request",
            description="Test description",
            service_name_snapshot=service.name,
            customer_name_snapshot="Test Customer",
            idempotency_key=uuid.uuid4(),
        )

    def test_create_offer_with_default_values(self):
        offer = Offer.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
        )

        self.assertEqual(offer.status, Offer.Status.ACTIVE)
        self.assertIsNone(offer.amount)
        self.assertEqual(offer.description, "")
        self.assertIsNotNone(offer.created_at)
        self.assertIsNotNone(offer.updated_at)

    def test_create_offer_with_optional_values(self):
        offer = Offer.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
            amount=Decimal("250000"),
            description="Service can be completed tomorrow.",
        )

        self.assertEqual(offer.amount, Decimal("250000"))
        self.assertEqual(
            offer.description,
            "Service can be completed tomorrow.",
        )

    def test_specialist_can_have_only_one_active_offer_per_request(self):
        Offer.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
        )

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Offer.objects.create(
                    service_request=self.service_request,
                    specialist=self.specialist,
                )

    def test_different_specialists_can_make_active_offers(self):
        first_offer = Offer.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
        )
        second_offer = Offer.objects.create(
            service_request=self.service_request,
            specialist=self.other_specialist,
        )

        self.assertNotEqual(first_offer.pk, second_offer.pk)

    def test_specialist_can_create_new_offer_after_withdrawing_previous(self):
        previous_offer = Offer.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
            status=Offer.Status.WITHDRAWN,
        )

        new_offer = Offer.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
        )

        self.assertEqual(previous_offer.status, Offer.Status.WITHDRAWN)
        self.assertEqual(new_offer.status, Offer.Status.ACTIVE)
        self.assertEqual(
            Offer.objects.filter(
                service_request=self.service_request,
                specialist=self.specialist,
            ).count(),
            2,
        )

    def test_specialist_can_create_active_offer_after_inactive_offer(self):
        Offer.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
            status=Offer.Status.INACTIVE,
        )

        new_offer = Offer.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
        )

        self.assertEqual(new_offer.status, Offer.Status.ACTIVE)

    def test_specialist_can_create_active_offer_after_selected_offer(self):
        Offer.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
            status=Offer.Status.SELECTED,
        )

        new_offer = Offer.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
        )

        self.assertEqual(new_offer.status, Offer.Status.ACTIVE)

    def test_different_requests_can_have_active_offers_from_same_specialist(self):
        another_request = ServiceRequest.objects.create(
            customer=self.customer,
            service=self.service_request.service,
            title="Another request",
            description="Another description",
            service_name_snapshot=self.service_request.service_name_snapshot,
            customer_name_snapshot="Test Customer",
            idempotency_key=uuid.uuid4(),
        )

        first_offer = Offer.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
        )
        second_offer = Offer.objects.create(
            service_request=another_request,
            specialist=self.specialist,
        )

        self.assertNotEqual(first_offer.service_request_id,
                            second_offer.service_request_id)

    def test_offer_string_representation(self):
        offer = Offer.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
        )

        self.assertEqual(
            str(offer),
            f"{self.specialist} - {self.service_request.id}",
        )

class OfferAPITests(APITestCase):
    def setUp(self):
        self.customer = User.objects.create_user(
            eitaa_user_id="offer-api-customer",
        )
        UserRole.objects.create(
            user=self.customer,
            role=UserRole.Role.CUSTOMER,
        )

        self.specialist = User.objects.create_user(
            eitaa_user_id="offer-api-specialist",
        )
        UserRole.objects.create(
            user=self.specialist,
            role=UserRole.Role.SPECIALIST,
        )

        self.other_specialist = User.objects.create_user(
            eitaa_user_id="offer-api-other-specialist",
        )
        UserRole.objects.create(
            user=self.other_specialist,
            role=UserRole.Role.SPECIALIST,
        )

        self.other_customer = User.objects.create_user(
            eitaa_user_id="offer-api-other-customer",
        )
        UserRole.objects.create(
            user=self.other_customer,
            role=UserRole.Role.CUSTOMER,
        )

        category = Category.objects.create(
            name="Offer API Services",
            slug="offer-api-services",
        )
        service = Service.objects.create(
            category=category,
            name="Offer API Service",
            slug="offer-api-service",
        )

        self.service_request = ServiceRequest.objects.create(
            customer=self.customer,
            service=service,
            title="Test request",
            description="Test description",
            service_name_snapshot=service.name,
            customer_name_snapshot="Test Customer",
            idempotency_key=uuid.uuid4(),
        )

        self.other_request = ServiceRequest.objects.create(
            customer=self.other_customer,
            service=service,
            title="Other request",
            description="Other description",
            service_name_snapshot=service.name,
            customer_name_snapshot="Other Customer",
            idempotency_key=uuid.uuid4(),
        )

        self.list_url = reverse("offers:offer-list-create")

        self.client = APIClient()

    def authenticate(self, user):
        self.client.force_authenticate(user=user)

    def test_specialist_can_create_offer(self):
        self.authenticate(self.specialist)

        with patch(
            "apps.offers.services.find_matching_specialists",
            return_value=[
                SimpleNamespace(user_id=self.specialist.id),
            ],
        ):
            response = self.client.post(
                self.list_url,
                {
                    "service_request_id": str(self.service_request.id),
                    "amount": "250000",
                    "description": "Test offer",
                },
                format="json",
            )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(Offer.objects.count(), 1)
        self.assertEqual(
            Offer.objects.get().amount,
            Decimal("250000"),
        )
        self.assertEqual(
            Notification.objects.filter(
                user=self.customer,
                event_type=Notification.EventType.NEW_OFFER,
                related_object_id=self.service_request.id,
            ).count(),
            1,
        )

    @patch(
        "apps.notifications.services.create_notification",
        side_effect=RuntimeError("Notification service failed."),
    )
    def test_specialist_can_create_offer_when_notification_fails(
        self,
        mock_create_notification,
    ):
        self.authenticate(self.specialist)

        with patch(
            "apps.offers.services.find_matching_specialists",
            return_value=[
                SimpleNamespace(user_id=self.specialist.id),
            ],
        ):
            with self.assertLogs(
                "apps.notifications.services",
                level="ERROR",
            ):
                response = self.client.post(
                    self.list_url,
                    {
                        "service_request_id": str(self.service_request.id),
                        "amount": "250000",
                        "description": "Test offer",
                    },
                    format="json",
                )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(Offer.objects.count(), 1)

        offer = Offer.objects.get()

        self.assertEqual(
            offer.service_request,
            self.service_request,
        )
        self.assertEqual(
            offer.specialist,
            self.specialist,
        )
        self.assertEqual(
            offer.amount,
            Decimal("250000"),
        )

        mock_create_notification.assert_called_once()

    def test_customer_cannot_create_offer(self):
        self.authenticate(self.customer)

        response = self.client.post(
            self.list_url,
            {
                "service_request_id": str(self.service_request.id),
                "amount": "250000",
                "description": "Test offer",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertEqual(Offer.objects.count(), 0)

    def test_specialist_can_list_own_offers(self):
        offer = Offer.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
        )

        Offer.objects.create(
            service_request=self.service_request,
            specialist=self.other_specialist,
        )

        self.authenticate(self.specialist)

        response = self.client.get(self.list_url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(str(response.data[0]["id"]), str(offer.id))

    def test_customer_can_list_offers_for_own_requests(self):
        own_offer = Offer.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
        )

        Offer.objects.create(
            service_request=self.other_request,
            specialist=self.other_specialist,
        )

        self.authenticate(self.customer)

        response = self.client.get(self.list_url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(
            str(response.data[0]["id"]),
            str(own_offer.id),
        )

    def test_customer_can_list_historical_offers_for_own_requests(self):
        active_offer = Offer.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
            status=Offer.Status.ACTIVE,
        )

        withdrawn_offer = Offer.objects.create(
            service_request=self.service_request,
            specialist=self.other_specialist,
            status=Offer.Status.WITHDRAWN,
        )

        inactive_offer = Offer.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
            status=Offer.Status.INACTIVE,
        )

        Offer.objects.create(
            service_request=self.other_request,
            specialist=self.specialist,
            status=Offer.Status.WITHDRAWN,
        )

        self.authenticate(self.customer)

        response = self.client.get(self.list_url)

        self.assertEqual(response.status_code, 200)

        returned_ids = {
            str(item["id"])
            for item in response.data
        }

        self.assertEqual(
            returned_ids,
            {
                str(active_offer.id),
                str(withdrawn_offer.id),
                str(inactive_offer.id),
            },
        )


    def test_specialist_cannot_list_historical_offers(self):
        active_offer = Offer.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
            status=Offer.Status.ACTIVE,
        )

        Offer.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
            status=Offer.Status.WITHDRAWN,
        )

        self.authenticate(self.specialist)

        response = self.client.get(self.list_url)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)

        self.assertEqual(
            str(response.data[0]["id"]),
            str(active_offer.id),
        )

    def test_customer_can_select_offer_for_own_request(self):
        offer = Offer.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
            status=Offer.Status.ACTIVE,
        )

        self.authenticate(self.customer)

        response = self.client.post(
            reverse("offers:offer-select", args=[offer.id]),
        )

        self.assertEqual(response.status_code, 201)

        offer.refresh_from_db()
        self.assertEqual(offer.status, Offer.Status.SELECTED)

        self.assertEqual(
            response.data["offer"]["id"],
            str(offer.id),
        )
        self.assertIn("conversation", response.data)

        conversation = Conversation.objects.get(
            service_request=self.service_request,
            specialist=self.specialist,
        )

        self.assertEqual(
            conversation.status,
            Conversation.Status.PENDING,
        )


    def test_customer_cannot_select_offer_for_another_customers_request(self):
        offer = Offer.objects.create(
            service_request=self.other_request,
            specialist=self.other_specialist,
            status=Offer.Status.ACTIVE,
        )

        self.authenticate(self.customer)

        response = self.client.post(
            reverse("offers:offer-select", args=[offer.id]),
        )

        self.assertEqual(response.status_code, 400)

        offer.refresh_from_db()
        self.assertEqual(offer.status, Offer.Status.ACTIVE)

        self.assertFalse(
            Conversation.objects.filter(
                service_request=self.other_request,
            ).exists()
        )

    def test_user_without_required_role_cannot_list_offers(self):
        user = User.objects.create_user(
            eitaa_user_id="offer-api-no-role",
        )
        self.authenticate(user)

        response = self.client.get(self.list_url)

        self.assertEqual(response.status_code, 403)

    def test_anonymous_user_cannot_list_offers(self):
        response = self.client.get(self.list_url)

        self.assertEqual(response.status_code, 403)

    def test_specialist_can_update_own_offer(self):
        offer = Offer.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
            amount=Decimal("100000"),
            description="Old description",
        )

        self.authenticate(self.specialist)

        response = self.client.put(
            reverse("offers:offer-detail", args=[offer.id]),
            {
                "amount": "300000",
                "description": "Updated description",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200)

        offer.refresh_from_db()

        self.assertEqual(offer.amount, Decimal("300000"))
        self.assertEqual(offer.description, "Updated description")

    def test_specialist_cannot_update_another_specialists_offer(self):
        offer = Offer.objects.create(
            service_request=self.service_request,
            specialist=self.other_specialist,
        )

        self.authenticate(self.specialist)

        response = self.client.put(
            reverse("offers:offer-detail", args=[offer.id]),
            {
                "amount": "300000",
                "description": "Unauthorized update",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 403)

        offer.refresh_from_db()
        self.assertIsNone(offer.amount)

    def test_specialist_can_withdraw_own_offer(self):
        offer = Offer.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
        )

        self.authenticate(self.specialist)

        response = self.client.delete(
            reverse("offers:offer-detail", args=[offer.id]),
        )

        self.assertEqual(response.status_code, 200)

        offer.refresh_from_db()
        self.assertEqual(offer.status, Offer.Status.WITHDRAWN)

    def test_specialist_cannot_withdraw_another_specialists_offer(self):
        offer = Offer.objects.create(
            service_request=self.service_request,
            specialist=self.other_specialist,
        )

        self.authenticate(self.specialist)

        response = self.client.delete(
            reverse("offers:offer-detail", args=[offer.id]),
        )

        self.assertEqual(response.status_code, 403)

        offer.refresh_from_db()
        self.assertEqual(offer.status, Offer.Status.ACTIVE)

def test_customer_can_list_historical_offers_for_own_requests(self):
    active_offer = Offer.objects.create(
        service_request=self.service_request,
        specialist=self.specialist,
        status=Offer.Status.ACTIVE,
    )
    withdrawn_offer = Offer.objects.create(
        service_request=self.service_request,
        specialist=self.other_specialist,
        status=Offer.Status.WITHDRAWN,
    )
    inactive_offer = Offer.objects.create(
        service_request=self.service_request,
        specialist=self.another_specialist,
        status=Offer.Status.INACTIVE,
    )

    Offer.objects.create(
        service_request=self.other_request,
        specialist=self.specialist,
        status=Offer.Status.WITHDRAWN,
    )

    self.authenticate(self.customer)

    response = self.client.get(self.list_url)

    self.assertEqual(response.status_code, 200)

    returned_ids = {
        str(item["id"])
        for item in response.data
    }

    self.assertEqual(
        returned_ids,
        {
            str(active_offer.id),
            str(withdrawn_offer.id),
            str(inactive_offer.id),
        },
    )


def test_specialist_cannot_list_historical_offers(self):
    active_offer = Offer.objects.create(
        service_request=self.service_request,
        specialist=self.specialist,
        status=Offer.Status.ACTIVE,
    )

    Offer.objects.create(
        service_request=self.service_request,
        specialist=self.specialist,
        status=Offer.Status.WITHDRAWN,
    )

    self.authenticate(self.specialist)

    response = self.client.get(self.list_url)

    self.assertEqual(response.status_code, 200)
    self.assertEqual(len(response.data), 1)
    self.assertEqual(
        str(response.data[0]["id"]),
        str(active_offer.id),
    )