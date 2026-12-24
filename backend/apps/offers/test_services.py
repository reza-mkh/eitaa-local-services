import uuid
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import patch

from django.core.exceptions import ValidationError
from django.test import TestCase

from apps.accounts.models import User, UserRole
from apps.catalog.models import Category, Service
from apps.offers.models import Offer

from apps.offers.services import (
    create_offer,
    update_offer,
    withdraw_offer,
    deactivate_active_offers,
    select_offer_and_request_conversation,
)
from apps.requests.models import (
    RequestSpecialistPermission,
    ServiceRequest,
)
from apps.conversations.models import Conversation

class OfferServiceTests(TestCase):
    def setUp(self):
        self.customer = User.objects.create_user(
            eitaa_user_id="offer-service-customer",
        )
        self.specialist = User.objects.create_user(
            eitaa_user_id="offer-service-specialist",
        )
        self.other_user = User.objects.create_user(
            eitaa_user_id="offer-service-other",
        )

        UserRole.objects.create(
            user=self.customer,
            role=UserRole.Role.CUSTOMER,
        )
        UserRole.objects.create(
            user=self.specialist,
            role=UserRole.Role.SPECIALIST,
        )

        category = Category.objects.create(
            name="Offer Service Tests",
            slug="offer-service-tests",
        )
        service = Service.objects.create(
            category=category,
            name="Offer Test Service",
            slug="offer-test-service",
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

        matcher_patcher = patch(
            "apps.offers.services.find_matching_specialists",
            return_value=[
                SimpleNamespace(user_id=self.specialist.id),
            ],
        )
        self.mock_matcher = matcher_patcher.start()
        self.addCleanup(matcher_patcher.stop)

    def test_create_offer_successfully(self):
        offer = create_offer(
            specialist=self.specialist,
            service_request_id=self.service_request.id,
            amount=250000,
            description="Test offer",
        )

        self.assertEqual(offer.specialist, self.specialist)
        self.assertEqual(offer.service_request, self.service_request)
        self.assertEqual(offer.amount, Decimal("250000"))
        self.assertEqual(offer.description, "Test offer")
        self.assertEqual(offer.status, Offer.Status.ACTIVE)

    @patch(
        "apps.notifications.services.create_notification",
        side_effect=RuntimeError("Notification service failed."),
    )
    def test_create_offer_succeeds_when_notification_fails(
        self,
        mock_create_notification,
    ):
        with self.assertLogs(
            "apps.notifications.services",
            level="ERROR",
        ):
            offer = create_offer(
                specialist=self.specialist,
                service_request_id=self.service_request.id,
                amount=250000,
                description="Test offer",
            )

        offer.refresh_from_db()

        self.assertTrue(
            Offer.objects.filter(
                id=offer.id,
                service_request=self.service_request,
                specialist=self.specialist,
                status=Offer.Status.ACTIVE,
            ).exists()
        )
        mock_create_notification.assert_called_once()

    def test_create_offer_without_optional_values(self):
        offer = create_offer(
            specialist=self.specialist,
            service_request_id=self.service_request.id,
        )

        self.assertIsNone(offer.amount)
        self.assertEqual(offer.description, "")

    def test_create_offer_requires_authentication(self):
        with self.assertRaises(ValidationError):
            create_offer(
                specialist=None,
                service_request_id=self.service_request.id,
            )

    def test_create_offer_requires_specialist_role(self):
        with self.assertRaises(ValidationError):
            create_offer(
                specialist=self.customer,
                service_request_id=self.service_request.id,
            )

    def test_create_offer_rejects_inactive_specialist(self):
        self.specialist.is_active = False
        self.specialist.save(update_fields=["is_active"])

        with self.assertRaises(ValidationError):
            create_offer(
                specialist=self.specialist,
                service_request_id=self.service_request.id,
            )

    def test_create_offer_rejects_non_active_request(self):
        self.service_request.status = ServiceRequest.Status.CANCELLED
        self.service_request.save(update_fields=["status"])

        with self.assertRaises(ValidationError):
            create_offer(
                specialist=self.specialist,
                service_request_id=self.service_request.id,
            )

    def test_create_offer_rejects_nonexistent_request(self):
        with self.assertRaises(ValidationError):
            create_offer(
                specialist=self.specialist,
                service_request_id=uuid.uuid4(),
            )

    def test_create_offer_requires_matching_specialist(self):
        self.mock_matcher.return_value = []

        with self.assertRaises(ValidationError):
            create_offer(
                specialist=self.specialist,
                service_request_id=self.service_request.id,
            )

    def test_create_offer_rejects_negative_amount(self):
        with self.assertRaises(ValidationError):
            create_offer(
                specialist=self.specialist,
                service_request_id=self.service_request.id,
                amount=-100,
            )

    def test_create_offer_rejects_invalid_amount(self):
        with self.assertRaises(ValidationError):
            create_offer(
                specialist=self.specialist,
                service_request_id=self.service_request.id,
                amount="invalid",
            )

    def test_create_offer_rejects_description_over_500_characters(self):
        with self.assertRaises(ValidationError):
            create_offer(
                specialist=self.specialist,
                service_request_id=self.service_request.id,
                description="x" * 501,
            )

    def test_create_offer_rejects_duplicate_active_offer(self):
        Offer.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
        )

        with self.assertRaises(ValidationError):
            create_offer(
                specialist=self.specialist,
                service_request_id=self.service_request.id,
            )

    def test_previous_offer_requires_customer_permission(self):
        Offer.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
            status=Offer.Status.INACTIVE,
        )

        with self.assertRaises(ValidationError):
            create_offer(
                specialist=self.specialist,
                service_request_id=self.service_request.id,
            )

    def test_previous_offer_allows_new_offer_with_customer_permission(self):
        Offer.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
            status=Offer.Status.INACTIVE,
        )

        RequestSpecialistPermission.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
            granted_by=self.customer,
        )

        offer = create_offer(
            specialist=self.specialist,
            service_request_id=self.service_request.id,
        )

        self.assertEqual(offer.status, Offer.Status.ACTIVE)

    def test_permission_granted_by_another_user_is_not_valid(self):
        Offer.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
            status=Offer.Status.INACTIVE,
        )

        RequestSpecialistPermission.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
            granted_by=self.other_user,
        )

        with self.assertRaises(ValidationError):
            create_offer(
                specialist=self.specialist,
                service_request_id=self.service_request.id,
            )

    def test_update_offer_successfully(self):
        offer = Offer.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
        )

        updated_offer = update_offer(
            offer_id=offer.id,
            specialist=self.specialist,
            amount=Decimal("350000"),
            description="Updated description",
        )

        self.assertEqual(updated_offer.amount, Decimal("350000"))
        self.assertEqual(
            updated_offer.description,
            "Updated description",
        )

    def test_update_offer_can_clear_optional_values(self):
        offer = Offer.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
            amount=Decimal("350000"),
            description="Old description",
        )

        updated_offer = update_offer(
            offer_id=offer.id,
            specialist=self.specialist,
            amount=None,
            description="",
        )

        self.assertIsNone(updated_offer.amount)
        self.assertEqual(updated_offer.description, "")

    def test_update_offer_rejects_another_specialist(self):
        offer = Offer.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
        )

        with self.assertRaises(ValidationError):
            update_offer(
                offer_id=offer.id,
                specialist=self.other_user,
            )

    def test_update_offer_rejects_withdrawn_offer(self):
        offer = Offer.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
            status=Offer.Status.WITHDRAWN,
        )

        with self.assertRaises(ValidationError):
            update_offer(
                offer_id=offer.id,
                specialist=self.specialist,
            )

    def test_update_offer_rejects_non_active_request(self):
        offer = Offer.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
        )

        self.service_request.status = ServiceRequest.Status.CANCELLED
        self.service_request.save(update_fields=["status"])

        with self.assertRaises(ValidationError):
            update_offer(
                offer_id=offer.id,
                specialist=self.specialist,
            )

    def test_withdraw_offer_successfully(self):
        offer = Offer.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
        )

        withdrawn_offer = withdraw_offer(
            offer_id=offer.id,
            specialist=self.specialist,
        )

        self.assertEqual(
            withdrawn_offer.status,
            Offer.Status.WITHDRAWN,
        )

    def test_withdraw_offer_rejects_another_specialist(self):
        offer = Offer.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
        )

        with self.assertRaises(ValidationError):
            withdraw_offer(
                offer_id=offer.id,
                specialist=self.other_user,
            )

    def test_withdraw_offer_rejects_non_active_offer(self):
        offer = Offer.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
            status=Offer.Status.SELECTED,
        )

        with self.assertRaises(ValidationError):
            withdraw_offer(
                offer_id=offer.id,
                specialist=self.specialist,
            )

    def test_deactivate_active_offers(self):
        first = Offer.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
        )
        second_specialist = User.objects.create_user(
            eitaa_user_id="offer-service-second-specialist",
        )
        second = Offer.objects.create(
            service_request=self.service_request,
            specialist=second_specialist,
        )

        count = deactivate_active_offers(self.service_request.id)

        first.refresh_from_db()
        second.refresh_from_db()

        self.assertEqual(count, 2)
        self.assertEqual(first.status, Offer.Status.INACTIVE)
        self.assertEqual(second.status, Offer.Status.INACTIVE)

    def test_deactivate_active_offers_preserves_other_requests(self):
        another_request = ServiceRequest.objects.create(
            customer=self.customer,
            service=self.service_request.service,
            title="Another request",
            description="Another description",
            service_name_snapshot=self.service_request.service_name_snapshot,
            customer_name_snapshot="Test Customer",
            idempotency_key=uuid.uuid4(),
        )

        other_offer = Offer.objects.create(
            service_request=another_request,
            specialist=self.specialist,
        )

        deactivate_active_offers(self.service_request.id)

        other_offer.refresh_from_db()
        self.assertEqual(other_offer.status, Offer.Status.ACTIVE)

    def test_select_offer_successfully(self):
        offer = Offer.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
            status=Offer.Status.ACTIVE,
        )

        second_specialist = User.objects.create_user(
            eitaa_user_id="offer-service-selection-second",
        )
        second_offer = Offer.objects.create(
            service_request=self.service_request,
            specialist=second_specialist,
            status=Offer.Status.ACTIVE,
        )

        selected_offer, conversation = (
            select_offer_and_request_conversation(
                offer_id=offer.id,
                customer=self.customer,
            )
        )

        offer.refresh_from_db()
        second_offer.refresh_from_db()

        self.assertEqual(
            selected_offer.status,
            Offer.Status.SELECTED,
        )
        self.assertEqual(
            offer.status,
            Offer.Status.SELECTED,
        )
        self.assertEqual(
            second_offer.status,
            Offer.Status.INACTIVE,
        )

        self.assertEqual(
            conversation.status,
            Conversation.Status.PENDING,
        )
        self.assertEqual(
            conversation.service_request_id,
            self.service_request.id,
        )
        self.assertEqual(
            conversation.specialist_id,
            self.specialist.id,
        )
        self.assertEqual(
            conversation.requested_by_id,
            self.customer.id,
        )

        self.service_request.refresh_from_db()
        self.assertEqual(
            self.service_request.status,
            ServiceRequest.Status.ACTIVE,
        )

    def test_select_offer_rejects_another_customer(self):
        offer = Offer.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
        )

        other_customer = User.objects.create_user(
            eitaa_user_id="offer-service-other-customer",
        )
        UserRole.objects.create(
            user=other_customer,
            role=UserRole.Role.CUSTOMER,
        )

        with self.assertRaises(ValidationError):
            select_offer_and_request_conversation(
                offer_id=offer.id,
                customer=other_customer,
            )

        offer.refresh_from_db()
        self.assertEqual(offer.status, Offer.Status.ACTIVE)

        self.assertFalse(
            Conversation.objects.filter(
                service_request=self.service_request,
            ).exists()
        )

    def test_select_offer_rejects_inactive_offer(self):
        offer = Offer.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
            status=Offer.Status.INACTIVE,
        )

        with self.assertRaises(ValidationError):
            select_offer_and_request_conversation(
                offer_id=offer.id,
                customer=self.customer,
            )

        offer.refresh_from_db()
        self.assertEqual(offer.status, Offer.Status.INACTIVE)

        self.assertFalse(
            Conversation.objects.filter(
                service_request=self.service_request,
            ).exists()
        )

    def test_select_offer_rejects_non_active_request(self):
        offer = Offer.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
            status=Offer.Status.ACTIVE,
        )

        self.service_request.status = ServiceRequest.Status.CANCELLED
        self.service_request.save(update_fields=["status"])

        with self.assertRaises(ValidationError):
            select_offer_and_request_conversation(
                offer_id=offer.id,
                customer=self.customer,
            )

        offer.refresh_from_db()
        self.assertEqual(offer.status, Offer.Status.ACTIVE)

        self.assertFalse(
            Conversation.objects.filter(
                service_request=self.service_request,
            ).exists()
        )

    @patch(
        "apps.offers.services.request_conversation",
        side_effect=ValidationError("Conversation creation failed."),
    )
    def test_select_offer_rolls_back_when_conversation_creation_fails(
        self,
        mock_request_conversation,
    ):
        offer = Offer.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
            status=Offer.Status.ACTIVE,
        )

        second_specialist = User.objects.create_user(
            eitaa_user_id="offer-service-rollback-second",
        )
        second_offer = Offer.objects.create(
            service_request=self.service_request,
            specialist=second_specialist,
            status=Offer.Status.ACTIVE,
        )

        with self.assertRaises(ValidationError):
            select_offer_and_request_conversation(
                offer_id=offer.id,
                customer=self.customer,
            )

        offer.refresh_from_db()
        second_offer.refresh_from_db()

        self.assertEqual(offer.status, Offer.Status.ACTIVE)
        self.assertEqual(second_offer.status, Offer.Status.ACTIVE)

        self.assertFalse(
            Conversation.objects.filter(
                service_request=self.service_request,
            ).exists()
        )

        mock_request_conversation.assert_called_once()

    def test_update_offer_rejects_inactive_specialist(self):
        offer = Offer.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
        )

        self.specialist.is_active = False
        self.specialist.save(update_fields=["is_active"])

        with self.assertRaises(ValidationError):
            update_offer(
                offer_id=offer.id,
                specialist=self.specialist,
                amount=Decimal("350000"),
                description="Updated description",
            )


    def test_update_offer_rejects_user_without_specialist_role(self):
        offer = Offer.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
        )

        with self.assertRaises(ValidationError):
            update_offer(
                offer_id=offer.id,
                specialist=self.other_user,
            )


    def test_withdraw_offer_rejects_inactive_specialist(self):
        offer = Offer.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
        )

        self.specialist.is_active = False
        self.specialist.save(update_fields=["is_active"])

        with self.assertRaises(ValidationError):
            withdraw_offer(
                offer_id=offer.id,
                specialist=self.specialist,
            )


    def test_withdraw_offer_rejects_user_without_specialist_role(self):
        offer = Offer.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
        )

        with self.assertRaises(ValidationError):
            withdraw_offer(
                offer_id=offer.id,
                specialist=self.other_user,
            )