import uuid
from apps.notifications.models import Notification
from django.core.exceptions import ValidationError
from django.test import TestCase

from apps.accounts.models import User, UserRole
from apps.catalog.models import Category, Service
from apps.conversations.models import Conversation
from apps.conversations.services import (
    request_conversation,
    approve_conversation,
    reject_conversation,
    close_conversation,
)
from apps.offers.models import Offer
from apps.requests.models import (
    RequestStatusHistory,
    ServiceRequest,
)


class ConversationServiceTests(TestCase):
    def setUp(self):
        self.customer = User.objects.create_user(
            eitaa_user_id="conversation-service-customer",
        )
        self.specialist = User.objects.create_user(
            eitaa_user_id="conversation-service-specialist",
        )
        self.other_specialist = User.objects.create_user(
            eitaa_user_id="conversation-service-other",
        )
        self.other_user = User.objects.create_user(
            eitaa_user_id="conversation-service-unrelated",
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
            name="Conversation Service Tests",
            slug="conversation-service-tests",
        )
        service = Service.objects.create(
            category=category,
            name="Conversation Test Service",
            slug="conversation-test-service",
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

        self.offer = Offer.objects.create(
            service_request=self.service_request,
            specialist=self.specialist,
            status=Offer.Status.ACTIVE,
        )

    def create_pending_conversation(self):
        return request_conversation(
            requested_by=self.customer,
            service_request_id=self.service_request.id,
            specialist_id=self.specialist.id,
        )

    def create_active_conversation(self):
        conversation = self.create_pending_conversation()
        return approve_conversation(
            conversation_id=conversation.id,
            responder=self.specialist,
        )

    def test_customer_can_request_conversation(self):
        conversation = self.create_pending_conversation()

        self.assertEqual(
            conversation.status,
            Conversation.Status.PENDING,
        )
        self.assertEqual(conversation.requested_by, self.customer)
        self.service_request.refresh_from_db()
        self.assertEqual(
            self.service_request.status,
            ServiceRequest.Status.ACTIVE,
        )

    def test_specialist_can_request_conversation(self):
        conversation = request_conversation(
            requested_by=self.specialist,
            service_request_id=self.service_request.id,
            specialist_id=self.specialist.id,
        )

        self.assertEqual(
            conversation.status,
            Conversation.Status.PENDING,
        )
        self.assertEqual(conversation.requested_by, self.specialist)

    def test_request_conversation_requires_authentication(self):
        with self.assertRaises(ValidationError):
            request_conversation(
                requested_by=None,
                service_request_id=self.service_request.id,
                specialist_id=self.specialist.id,
            )

    def test_request_conversation_rejects_unrelated_user(self):
        with self.assertRaises(ValidationError):
            request_conversation(
                requested_by=self.other_user,
                service_request_id=self.service_request.id,
                specialist_id=self.specialist.id,
            )

    def test_request_conversation_rejects_user_without_specialist_role(
        self,
    ):
        with self.assertRaises(ValidationError):
            request_conversation(
                requested_by=self.customer,
                service_request_id=self.service_request.id,
                specialist_id=self.other_user.id,
            )

    def test_request_conversation_requires_eligible_offer(self):
        self.offer.status = Offer.Status.INACTIVE
        self.offer.save(update_fields=["status"])

        with self.assertRaises(ValidationError):
            self.create_pending_conversation()

    def test_request_conversation_accepts_selected_offer(self):
        self.offer.status = Offer.Status.SELECTED
        self.offer.save(update_fields=["status"])

        conversation = self.create_pending_conversation()

        self.assertEqual(
            conversation.status,
            Conversation.Status.PENDING,
        )

    def test_request_conversation_rejects_non_active_request(self):
        self.service_request.status = ServiceRequest.Status.CANCELLED
        self.service_request.save(update_fields=["status"])

        with self.assertRaises(ValidationError):
            self.create_pending_conversation()

    def test_request_conversation_rejects_duplicate_open_conversation(
        self,
    ):
        self.create_pending_conversation()

        with self.assertRaises(ValidationError):
            self.create_pending_conversation()

    def test_approve_conversation_successfully(self):
        conversation = self.create_pending_conversation()

        approved = approve_conversation(
            conversation_id=conversation.id,
            responder=self.specialist,
        )

        self.assertEqual(approved.status, Conversation.Status.ACTIVE)
        self.assertIsNotNone(approved.responded_at)

        self.service_request.refresh_from_db()
        self.assertEqual(
            self.service_request.status,
            ServiceRequest.Status.IN_CONVERSATION,
        )

    def test_approval_creates_request_status_history(self):
        conversation = self.create_pending_conversation()

        approve_conversation(
            conversation_id=conversation.id,
            responder=self.specialist,
        )

        history = RequestStatusHistory.objects.get(
            service_request=self.service_request,
        )

        self.assertEqual(
            history.from_status,
            ServiceRequest.Status.ACTIVE,
        )
        self.assertEqual(
            history.to_status,
            ServiceRequest.Status.IN_CONVERSATION,
        )
        self.assertEqual(history.changed_by, self.specialist)

    def test_requester_cannot_approve_own_conversation(self):
        conversation = self.create_pending_conversation()

        with self.assertRaises(ValidationError):
            approve_conversation(
                conversation_id=conversation.id,
                responder=self.customer,
            )

    def test_unrelated_user_cannot_approve_conversation(self):
        conversation = self.create_pending_conversation()

        with self.assertRaises(ValidationError):
            approve_conversation(
                conversation_id=conversation.id,
                responder=self.other_user,
            )

    def test_non_pending_conversation_cannot_be_approved(self):
        conversation = self.create_active_conversation()

        with self.assertRaises(ValidationError):
            approve_conversation(
                conversation_id=conversation.id,
                responder=self.specialist,
            )

    def test_reject_conversation_successfully(self):
        conversation = self.create_pending_conversation()

        rejected = reject_conversation(
            conversation_id=conversation.id,
            responder=self.specialist,
            reason="Not available.",
        )

        self.assertEqual(rejected.status, Conversation.Status.REJECTED)
        self.assertEqual(rejected.response_reason, "Not available.")
        self.assertIsNotNone(rejected.responded_at)

        self.service_request.refresh_from_db()
        self.assertEqual(
            self.service_request.status,
            ServiceRequest.Status.ACTIVE,
        )

    def test_reject_conversation_without_reason(self):
        conversation = self.create_pending_conversation()

        rejected = reject_conversation(
            conversation_id=conversation.id,
            responder=self.specialist,
        )

        self.assertEqual(rejected.response_reason, "")

    def test_requester_cannot_reject_own_conversation(self):
        conversation = self.create_pending_conversation()

        with self.assertRaises(ValidationError):
            reject_conversation(
                conversation_id=conversation.id,
                responder=self.customer,
            )

    def test_close_conversation_successfully(self):
        conversation = self.create_active_conversation()

        closed = close_conversation(
            conversation_id=conversation.id,
            closed_by=self.customer,
            reason="Conversation completed.",
        )

        self.assertEqual(closed.status, Conversation.Status.CLOSED)
        self.assertEqual(closed.closed_by, self.customer)
        self.assertEqual(
            closed.close_reason,
            "Conversation completed.",
        )
        self.assertIsNotNone(closed.closed_at)

        self.service_request.refresh_from_db()
        self.assertEqual(
            self.service_request.status,
            ServiceRequest.Status.ACTIVE,
        )

    def test_close_conversation_without_reason(self):
        conversation = self.create_active_conversation()

        closed = close_conversation(
            conversation_id=conversation.id,
            closed_by=self.customer,
        )

        self.assertEqual(closed.close_reason, "")

    def test_specialist_can_close_own_conversation(self):
        conversation = self.create_active_conversation()

        closed = close_conversation(
            conversation_id=conversation.id,
            closed_by=self.specialist,
        )

        self.assertEqual(closed.status, Conversation.Status.CLOSED)

    def test_unrelated_user_cannot_close_conversation(self):
        conversation = self.create_active_conversation()

        with self.assertRaises(ValidationError):
            close_conversation(
                conversation_id=conversation.id,
                closed_by=self.other_user,
            )

    def test_pending_conversation_cannot_be_closed(self):
        conversation = self.create_pending_conversation()

        with self.assertRaises(ValidationError):
            close_conversation(
                conversation_id=conversation.id,
                closed_by=self.customer,
            )

    def test_closing_one_of_multiple_active_conversations_keeps_request_in_conversation(
        self,
    ):
        first = self.create_active_conversation()

        Offer.objects.create(
            service_request=self.service_request,
            specialist=self.other_specialist,
            status=Offer.Status.ACTIVE,
        )

        second_pending = request_conversation(
            requested_by=self.customer,
            service_request_id=self.service_request.id,
            specialist_id=self.other_specialist.id,
        )
        second = approve_conversation(
            conversation_id=second_pending.id,
            responder=self.other_specialist,
        )

        close_conversation(
            conversation_id=first.id,
            closed_by=self.customer,
        )

        self.service_request.refresh_from_db()
        second.refresh_from_db()

        self.assertEqual(
            self.service_request.status,
            ServiceRequest.Status.IN_CONVERSATION,
        )
        self.assertEqual(second.status, Conversation.Status.ACTIVE)

    def test_closing_last_active_conversation_returns_request_to_active(
        self,
    ):
        conversation = self.create_active_conversation()

        close_conversation(
            conversation_id=conversation.id,
            closed_by=self.customer,
        )

        self.service_request.refresh_from_db()
        self.assertEqual(
            self.service_request.status,
            ServiceRequest.Status.ACTIVE,
        )

    def test_new_conversation_can_be_requested_after_previous_is_closed(
        self,
    ):
        conversation = self.create_active_conversation()

        close_conversation(
            conversation_id=conversation.id,
            closed_by=self.customer,
        )

        new_conversation = self.create_pending_conversation()

        self.assertEqual(
            new_conversation.status,
            Conversation.Status.PENDING,
        )

    def test_rejected_conversation_does_not_change_request_status(self):
        conversation = self.create_pending_conversation()

        reject_conversation(
            conversation_id=conversation.id,
            responder=self.specialist,
        )

        self.service_request.refresh_from_db()
        self.assertEqual(
            self.service_request.status,
            ServiceRequest.Status.ACTIVE,
        )


    def test_customer_conversation_request_notifies_specialist(self):
        conversation = self.create_pending_conversation()

        notification = Notification.objects.get(
            user=self.specialist,
            event_type=Notification.EventType.CONVERSATION_REQUESTED,
        )

        self.assertEqual(
            notification.related_object_id,
            conversation.id,
        )
        self.assertEqual(
            notification.related_object_type,
            "conversations.conversation",
        )
        self.assertTrue(notification.delivery.status == "skipped")

    def test_specialist_conversation_request_notifies_customer(self):
        conversation = request_conversation(
            self.specialist,
            self.service_request.id,
            self.specialist.id,
        )

        notification = Notification.objects.get(
            user=self.customer,
            event_type=Notification.EventType.CONVERSATION_REQUESTED,
        )

        self.assertEqual(
            notification.related_object_id,
            conversation.id,
        )

    def test_approving_conversation_notifies_requester(self):
        conversation = self.create_pending_conversation()

        approve_conversation(
            conversation.id,
            self.specialist,
        )

        notification = Notification.objects.get(
            user=self.customer,
            event_type=Notification.EventType.CONVERSATION_APPROVED,
        )

        self.assertEqual(
            notification.related_object_id,
            conversation.id,
        )

    def test_rejecting_conversation_notifies_requester_with_reason(self):
        conversation = self.create_pending_conversation()

        reject_conversation(
            conversation.id,
            self.specialist,
            reason="زمان مناسبی ندارم.",
        )

        notification = Notification.objects.get(
            user=self.customer,
            event_type=Notification.EventType.CONVERSATION_REJECTED,
        )

        self.assertIn("زمان مناسبی ندارم.", notification.message)

    def test_closing_conversation_notifies_other_participant(self):
        conversation = self.create_active_conversation()

        close_conversation(
            conversation.id,
            self.customer,
            reason="تصمیم به ادامه همکاری ندارم.",
        )

        notification = Notification.objects.get(
            user=self.specialist,
            event_type=Notification.EventType.CONVERSATION_CLOSED,
        )

        self.assertIn(
            "تصمیم به ادامه همکاری ندارم.",
            notification.message,
        )

    def test_closing_conversation_by_specialist_notifies_customer(self):
        conversation = self.create_active_conversation()

        close_conversation(
            conversation.id,
            self.specialist,
        )

        self.assertTrue(
            Notification.objects.filter(
                user=self.customer,
                event_type=Notification.EventType.CONVERSATION_CLOSED,
                related_object_id=conversation.id,
            ).exists()
        )

    def test_failed_conversation_request_does_not_create_notification(self):
        self.offer.status = Offer.Status.INACTIVE
        self.offer.save(update_fields=["status"])

        with self.assertRaises(ValidationError):
            request_conversation(
                self.customer,
                self.service_request.id,
                self.specialist.id,
            )

        self.assertFalse(
            Notification.objects.filter(
                event_type=Notification.EventType.CONVERSATION_REQUESTED,
            ).exists()
        )
