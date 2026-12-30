import uuid

from django.db import IntegrityError, transaction
from django.test import TestCase

from apps.accounts.models import User
from apps.catalog.models import Category, Service
from apps.requests.models import ServiceRequest
from apps.conversations.models import Conversation
from unittest.mock import patch

from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from apps.accounts.models import UserRole
from apps.offers.models import Offer
from apps.conversations.services import (
    approve_conversation,
    close_conversation,
    reject_conversation,
)
from unittest.mock import patch

from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from apps.accounts.models import UserRole
from apps.offers.models import Offer


class ConversationModelTests(TestCase):
    def setUp(self):
        self.customer = User.objects.create_user(
            eitaa_user_id="conversation-customer",
        )
        self.specialist = User.objects.create_user(
            eitaa_user_id="conversation-specialist",
        )
        self.other_specialist = User.objects.create_user(
            eitaa_user_id="conversation-other-specialist",
        )

        category = Category.objects.create(
            name="Conversation Services",
            slug="conversation-services",
        )
        service = Service.objects.create(
            category=category,
            name="Conversation Service",
            slug="conversation-service",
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

    def test_create_conversation_with_default_values(self):
        conversation = Conversation.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
            requested_by=self.customer,
        )

        self.assertEqual(
            conversation.status,
            Conversation.Status.PENDING,
        )
        self.assertIsNone(conversation.responded_at)
        self.assertIsNone(conversation.closed_at)
        self.assertIsNone(conversation.closed_by)
        self.assertEqual(conversation.response_reason, "")
        self.assertEqual(conversation.close_reason, "")
        self.assertIsNotNone(conversation.requested_at)
        self.assertIsNotNone(conversation.updated_at)

    def test_specialist_can_initiate_conversation(self):
        conversation = Conversation.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
            requested_by=self.specialist,
        )

        self.assertEqual(
            conversation.requested_by,
            self.specialist,
        )

    def test_customer_can_initiate_conversation(self):
        conversation = Conversation.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
            requested_by=self.customer,
        )

        self.assertEqual(
            conversation.requested_by,
            self.customer,
        )

    def test_specialist_can_have_only_one_pending_or_active_conversation_per_request(
        self,
    ):
        Conversation.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
            requested_by=self.customer,
            status=Conversation.Status.PENDING,
        )

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Conversation.objects.create(
                    service_request=self.service_request,
                    specialist=self.specialist,
                    requested_by=self.specialist,
                    status=Conversation.Status.ACTIVE,
                )

    def test_active_conversation_prevents_another_pending_conversation(self):
        Conversation.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
            requested_by=self.customer,
            status=Conversation.Status.ACTIVE,
        )

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Conversation.objects.create(
                    service_request=self.service_request,
                    specialist=self.specialist,
                    requested_by=self.specialist,
                    status=Conversation.Status.PENDING,
                )

    def test_different_specialists_can_have_conversations_for_same_request(
        self,
    ):
        first = Conversation.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
            requested_by=self.customer,
        )
        second = Conversation.objects.create(
            service_request=self.service_request,
            specialist=self.other_specialist,
            requested_by=self.customer,
        )

        self.assertNotEqual(first.pk, second.pk)

    def test_new_conversation_can_be_created_after_previous_is_rejected(
        self,
    ):
        previous = Conversation.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
            requested_by=self.customer,
            status=Conversation.Status.REJECTED,
        )

        new_conversation = Conversation.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
            requested_by=self.specialist,
        )

        self.assertEqual(previous.status, Conversation.Status.REJECTED)
        self.assertEqual(
            new_conversation.status,
            Conversation.Status.PENDING,
        )

    def test_new_conversation_can_be_created_after_previous_is_closed(self):
        previous = Conversation.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
            requested_by=self.customer,
            status=Conversation.Status.CLOSED,
        )

        new_conversation = Conversation.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
            requested_by=self.specialist,
        )

        self.assertEqual(previous.status, Conversation.Status.CLOSED)
        self.assertEqual(
            new_conversation.status,
            Conversation.Status.PENDING,
        )

    def test_response_and_close_information_can_be_saved(self):
        conversation = Conversation.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
            requested_by=self.customer,
            status=Conversation.Status.CLOSED,
            responded_at=None,
            response_reason="",
            closed_by=self.specialist,
            close_reason="The parties decided not to continue.",
        )

        self.assertEqual(conversation.closed_by, self.specialist)
        self.assertEqual(
            conversation.close_reason,
            "The parties decided not to continue.",
        )

    def test_conversation_string_representation(self):
        conversation = Conversation.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
            requested_by=self.customer,
        )

        self.assertEqual(
            str(conversation),
            f"{self.specialist} - {self.service_request.id}",
        )

class ConversationAPITests(TestCase):
    def setUp(self):
        self.client = APIClient()

        self.customer = User.objects.create_user(
            eitaa_user_id="api-conversation-customer",
        )
        self.specialist = User.objects.create_user(
            eitaa_user_id="api-conversation-specialist",
        )
        self.other_specialist = User.objects.create_user(
            eitaa_user_id="api-conversation-other-specialist",
        )

        UserRole.objects.create(
            user=self.customer,
            role=UserRole.Role.CUSTOMER,
        )
        UserRole.objects.create(
            user=self.specialist,
            role=UserRole.Role.SPECIALIST,
        )
        UserRole.objects.create(
            user=self.other_specialist,
            role=UserRole.Role.SPECIALIST,
        )

        category = Category.objects.create(
            name="API Conversation Services",
            slug="api-conversation-services",
        )
        service = Service.objects.create(
            category=category,
            name="API Conversation Service",
            slug="api-conversation-service",
        )

        self.service_request = ServiceRequest.objects.create(
            customer=self.customer,
            service=service,
            title="API test request",
            description="API test description",
            service_name_snapshot=service.name,
            customer_name_snapshot="API Customer",
            idempotency_key=uuid.uuid4(),
        )

        self.offer = Offer.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
            amount=100000,
            description="Test offer",
        )

        self.list_url = reverse("conversations:conversation-list-create")

    def authenticate(self, user):
        self.client.force_authenticate(user=user)

    def create_conversation(self, requested_by=None):
        return Conversation.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
            requested_by=requested_by or self.customer,
        )

    def test_anonymous_user_cannot_list_conversations(self):
        response = self.client.get(self.list_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_anonymous_user_cannot_create_conversation(self):
        response = self.client.post(
            self.list_url,
            {
                "service_request_id": str(self.service_request.pk),
                "specialist_id": str(self.specialist.pk),
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    @patch("apps.conversations.services._notify_conversation_participant")
    def test_customer_can_create_conversation(self, notify_mock):
        self.authenticate(self.customer)

        response = self.client.post(
            self.list_url,
            {
                "service_request_id": str(self.service_request.pk),
                "specialist_id": str(self.specialist.pk),
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED,
        )
        self.assertEqual(
            Conversation.objects.count(),
            1,
        )

        conversation = Conversation.objects.get()

        self.assertEqual(
            conversation.requested_by,
            self.customer,
        )
        self.assertEqual(
            conversation.status,
            Conversation.Status.PENDING,
        )
        notify_mock.assert_called_once()

    @patch("apps.conversations.services._notify_conversation_participant")
    def test_specialist_can_initiate_conversation(self, notify_mock):
        self.authenticate(self.specialist)

        response = self.client.post(
            self.list_url,
            {
                "service_request_id": str(self.service_request.pk),
                "specialist_id": str(self.specialist.pk),
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED,
        )

        conversation = Conversation.objects.get()

        self.assertEqual(
            conversation.requested_by,
            self.specialist,
        )

    def test_user_sees_only_own_conversations(self):
        own_conversation = self.create_conversation()

        other_request = ServiceRequest.objects.create(
            customer=self.other_specialist,
            service=self.service_request.service,
            title="Other request",
            description="Other description",
            service_name_snapshot=self.service_request.service_name_snapshot,
            customer_name_snapshot="Other Customer",
            idempotency_key=uuid.uuid4(),
        )

        other_conversation = Conversation.objects.create(
            service_request=other_request,
            specialist=self.other_specialist,
            requested_by=self.other_specialist,
        )

        self.authenticate(self.customer)

        response = self.client.get(self.list_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )
        returned_ids = {
            item["id"] for item in response.data
        }

        self.assertEqual(
            returned_ids,
            {str(own_conversation.pk)},
        )
        self.assertNotIn(
            str(other_conversation.pk),
            returned_ids,
        )
    def test_specialist_sees_only_own_conversations(self):
        own_conversation = self.create_conversation()

        other_conversation = Conversation.objects.create(
            service_request=self.service_request,
            specialist=self.other_specialist,
            requested_by=self.customer,
        )

        self.authenticate(self.specialist)

        response = self.client.get(self.list_url)

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        returned_ids = {
            item["id"] for item in response.data
        }

        self.assertEqual(
            returned_ids,
            {str(own_conversation.pk)},
        )
        self.assertNotIn(
            str(other_conversation.pk),
            returned_ids,
        )
    def test_unrelated_user_cannot_access_conversation_action(self):
        conversation = self.create_conversation()
        self.authenticate(self.other_specialist)

        url = reverse(
            "conversations:conversation-action",
            kwargs={
                "conversation_id": conversation.pk,
                "action": "approve",
            },
        )

        response = self.client.post(url, {}, format="json")

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND,
        )

    @patch("apps.conversations.services._notify_conversation_participant")
    def test_specialist_can_approve_customer_conversation(
        self,
        notify_mock,
    ):
        conversation = self.create_conversation()
        self.authenticate(self.specialist)

        url = reverse(
            "conversations:conversation-action",
            kwargs={
                "conversation_id": conversation.pk,
                "action": "approve",
            },
        )

        response = self.client.post(url, {}, format="json")

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        conversation.refresh_from_db()
        self.service_request.refresh_from_db()

        self.assertEqual(
            conversation.status,
            Conversation.Status.ACTIVE,
        )
        self.assertEqual(
            self.service_request.status,
            ServiceRequest.Status.IN_CONVERSATION,
        )
        notify_mock.assert_called_once()

    @patch("apps.conversations.services._notify_conversation_participant")
    def test_specialist_can_reject_customer_conversation(
        self,
        notify_mock,
    ):
        conversation = self.create_conversation()
        self.authenticate(self.specialist)

        url = reverse(
            "conversations:conversation-action",
            kwargs={
                "conversation_id": conversation.pk,
                "action": "reject",
            },
        )

        response = self.client.post(
            url,
            {"reason": "Not available"},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        conversation.refresh_from_db()

        self.assertEqual(
            conversation.status,
            Conversation.Status.REJECTED,
        )
        self.assertEqual(
            conversation.response_reason,
            "Not available",
        )
        notify_mock.assert_called_once()

    @patch("apps.conversations.services._notify_conversation_participant")
    def test_participant_can_close_active_conversation(
        self,
        notify_mock,
    ):
        conversation = self.create_conversation(
            requested_by=self.customer,
        )
        conversation.status = Conversation.Status.ACTIVE
        conversation.save(update_fields=["status"])

        self.service_request.status = (
            ServiceRequest.Status.IN_CONVERSATION
        )
        self.service_request.save(update_fields=["status"])

        self.authenticate(self.customer)

        url = reverse(
            "conversations:conversation-action",
            kwargs={
                "conversation_id": conversation.pk,
                "action": "close",
            },
        )

        response = self.client.post(
            url,
            {"reason": "Conversation completed"},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        conversation.refresh_from_db()
        self.service_request.refresh_from_db()

        self.assertEqual(
            conversation.status,
            Conversation.Status.CLOSED,
        )
        self.assertEqual(
            conversation.closed_by,
            self.customer,
        )
        self.assertEqual(
            self.service_request.status,
            ServiceRequest.Status.ACTIVE,
        )
        notify_mock.assert_called_once()