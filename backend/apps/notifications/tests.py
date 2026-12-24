
import uuid

from django.db import IntegrityError, transaction
from django.test import TestCase

from apps.accounts.models import User
from apps.notifications.models import (
    Notification,
    NotificationDelivery,
    UserNotificationPreference,
)


class NotificationModelTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            eitaa_user_id="notification-user-1",
            first_name="Test",
            last_name="User",
        )
        self.other_user = User.objects.create_user(
            eitaa_user_id="notification-user-2",
            first_name="Other",
            last_name="User",
        )

    def create_notification(self, user=None, deduplication_key=None):
        return Notification.objects.create(
            user=user or self.user,
            title="Test notification",
            message="Test message",
            event_type=Notification.EventType.NEW_OFFER,
            deduplication_key=deduplication_key,
        )

    def test_notification_default_values(self):
        notification = self.create_notification()

        self.assertFalse(notification.is_read)
        self.assertFalse(notification.is_deleted)
        self.assertFalse(notification.is_archived)
        self.assertIsNone(notification.read_at)

    def test_duplicate_deduplication_key_for_same_user_is_rejected(self):
        self.create_notification(deduplication_key="event-1")

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                self.create_notification(deduplication_key="event-1")

    def test_same_deduplication_key_for_different_users_is_allowed(self):
        first = self.create_notification(
            user=self.user,
            deduplication_key="event-1",
        )
        second = self.create_notification(
            user=self.other_user,
            deduplication_key="event-1",
        )

        self.assertNotEqual(first.user_id, second.user_id)

    def test_user_notification_preference_defaults_to_enabled(self):
        preference = UserNotificationPreference.objects.create(
            user=self.user,
        )

        self.assertTrue(preference.normal_notifications_enabled)

    def test_user_can_have_only_one_notification_preference(self):
        UserNotificationPreference.objects.create(user=self.user)

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                UserNotificationPreference.objects.create(user=self.user)

    def test_notification_delivery_defaults(self):
        notification = self.create_notification()
        delivery = NotificationDelivery.objects.create(
            notification=notification,
        )

        self.assertEqual(
            delivery.channel,
            NotificationDelivery.Channel.EITAA_DIRECT,
        )
        self.assertEqual(
            delivery.status,
            NotificationDelivery.Status.PENDING,
        )
        self.assertEqual(delivery.attempt_count, 0)

    def test_notification_can_have_only_one_delivery_record(self):
        notification = self.create_notification()
        NotificationDelivery.objects.create(notification=notification)

        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                NotificationDelivery.objects.create(
                    notification=notification,
                )
