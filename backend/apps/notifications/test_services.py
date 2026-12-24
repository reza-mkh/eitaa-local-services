
import uuid

from django.core.exceptions import ValidationError
from django.test import TestCase

from apps.accounts.models import User
from apps.catalog.models import Category
from apps.notifications.models import (
    Notification,
    NotificationDelivery,
    UserNotificationPreference,
)
from unittest.mock import patch
from apps.notifications.services import (
    create_notification,
    create_notification_safely,
    delete_notification,
    mark_notification_as_read,
)

class NotificationServiceTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            eitaa_user_id="notification-service-user-1",
            first_name="Test",
            last_name="User",
        )
        self.other_user = User.objects.create_user(
            eitaa_user_id="notification-service-user-2",
            first_name="Other",
            last_name="User",
        )

    def create_notification(self, **kwargs):
        defaults = {
            "user": self.user,
            "title": "New offer",
            "message": "A specialist sent a new offer.",
            "event_type": Notification.EventType.NEW_OFFER,
        }
        defaults.update(kwargs)
        return create_notification(**defaults)

    def test_create_notification_successfully(self):
        notification = self.create_notification()

        self.assertIsNotNone(notification)
        self.assertEqual(notification.user, self.user)
        self.assertEqual(notification.title, "New offer")
        self.assertFalse(notification.is_read)

    def test_notification_delivery_is_skipped_by_default(self):
        notification = self.create_notification()

        delivery = notification.delivery

        self.assertEqual(
            delivery.status,
            NotificationDelivery.Status.SKIPPED,
        )
        self.assertEqual(delivery.attempt_count, 0)

    def test_direct_delivery_can_be_marked_pending(self):
        notification = self.create_notification(
            direct_delivery_allowed=True,
        )

        self.assertEqual(
            notification.delivery.status,
            NotificationDelivery.Status.PENDING,
        )

    def test_duplicate_notification_returns_existing_record(self):
        first = self.create_notification(
            deduplication_key="new-offer-123",
        )
        second = self.create_notification(
            deduplication_key="new-offer-123",
        )

        self.assertEqual(first.id, second.id)
        self.assertEqual(Notification.objects.count(), 1)
        self.assertEqual(NotificationDelivery.objects.count(), 1)

    def test_same_key_is_allowed_for_different_users(self):
        first = self.create_notification(
            deduplication_key="shared-event",
        )
        second = self.create_notification(
            user=self.other_user,
            deduplication_key="shared-event",
        )

        self.assertNotEqual(first.id, second.id)
        self.assertEqual(Notification.objects.count(), 2)

    def test_normal_notification_is_skipped_when_preference_disabled(self):
        UserNotificationPreference.objects.create(
            user=self.user,
            normal_notifications_enabled=False,
        )

        notification = self.create_notification()

        self.assertIsNone(notification)
        self.assertEqual(Notification.objects.count(), 0)

    def test_essential_notification_ignores_disabled_preference(self):
        UserNotificationPreference.objects.create(
            user=self.user,
            normal_notifications_enabled=False,
        )

        notification = self.create_notification(is_essential=True)

        self.assertIsNotNone(notification)
        self.assertEqual(Notification.objects.count(), 1)

    def test_duplicate_is_returned_even_if_preference_later_disabled(self):
        first = self.create_notification(
            deduplication_key="event-before-disable",
        )
        UserNotificationPreference.objects.filter(user=self.user).update(
            normal_notifications_enabled=False,
        )

        second = self.create_notification(
            deduplication_key="event-before-disable",
        )

        self.assertEqual(first.id, second.id)

    def test_notification_title_is_trimmed(self):
        notification = self.create_notification(title="  New offer  ")

        self.assertEqual(notification.title, "New offer")

    def test_empty_title_is_rejected(self):
        with self.assertRaises(ValidationError):
            self.create_notification(title="  ")

    def test_empty_message_is_rejected(self):
        with self.assertRaises(ValidationError):
            self.create_notification(message="  ")

    def test_invalid_event_type_is_rejected(self):
        with self.assertRaises(ValidationError):
            self.create_notification(event_type="invalid_event")

    def test_long_deduplication_key_is_rejected(self):
        with self.assertRaises(ValidationError):
            self.create_notification(deduplication_key="x" * 256)

    def test_related_object_reference_is_saved(self):
        category = Category.objects.create(
            name="Test category",
            slug="test-category",
        )

        notification = self.create_notification(
            related_object=category,
        )

        self.assertEqual(
            notification.related_object_type,
            "catalog.category",
        )
        self.assertEqual(
            notification.related_object_id,
            category.id,
        )

    def test_unsaved_related_object_is_rejected(self):
        category = Category(
            name="Unsaved category",
            slug="unsaved-category",
        )

        with self.assertRaises(ValidationError):
            self.create_notification(related_object=category)

    def test_mark_notification_as_read(self):
        notification = self.create_notification()

        result = mark_notification_as_read(
            self.user,
            notification.id,
        )

        notification.refresh_from_db()

        self.assertTrue(notification.is_read)
        self.assertIsNotNone(notification.read_at)
        self.assertEqual(result.id, notification.id)

    def test_reading_again_does_not_change_read_at(self):
        notification = self.create_notification()

        mark_notification_as_read(self.user, notification.id)
        notification.refresh_from_db()
        original_read_at = notification.read_at

        mark_notification_as_read(self.user, notification.id)
        notification.refresh_from_db()

        self.assertEqual(notification.read_at, original_read_at)

    def test_user_cannot_read_another_users_notification(self):
        notification = self.create_notification()

        with self.assertRaises(ValidationError):
            mark_notification_as_read(
                self.other_user,
                notification.id,
            )

    def test_deleted_notification_cannot_be_marked_as_read(self):
        notification = self.create_notification()
        Notification.objects.filter(pk=notification.id).update(
            is_deleted=True,
        )

        with self.assertRaises(ValidationError):
            mark_notification_as_read(
                self.user,
                notification.id,
            )

    def test_only_ten_read_notifications_remain_unarchived(self):
        notifications = [
            self.create_notification(
                deduplication_key=f"read-limit-{index}",
            )
            for index in range(12)
        ]

        for notification in notifications:
            mark_notification_as_read(
                self.user,
                notification.id,
            )

        unarchived_count = Notification.objects.filter(
            user=self.user,
            is_read=True,
            is_deleted=False,
            is_archived=False,
        ).count()

        archived_count = Notification.objects.filter(
            user=self.user,
            is_archived=True,
        ).count()

        self.assertEqual(unarchived_count, 10)
        self.assertEqual(archived_count, 2)

        archived_ids = set(
            Notification.objects.filter(
                user=self.user,
                is_archived=True,
            ).values_list("id", flat=True)
        )

        expected_archived_ids = {
            notifications[0].id,
            notifications[1].id,
        }

        self.assertEqual(archived_ids, expected_archived_ids)

    def test_unread_notifications_are_not_archived_by_read_limit(self):
        notifications = [
            self.create_notification(
                deduplication_key=f"unread-limit-{index}",
            )
            for index in range(12)
        ]

        for notification in notifications[:11]:
            mark_notification_as_read(self.user, notification.id)

        unread_count = Notification.objects.filter(
            user=self.user,
            is_read=False,
            is_archived=False,
        ).count()

        self.assertEqual(unread_count, 1)

    def test_delete_notification(self):
        notification = self.create_notification()

        result = delete_notification(
            self.user,
            notification.id,
        )

        notification.refresh_from_db()

        self.assertTrue(notification.is_deleted)
        self.assertEqual(result.id, notification.id)

    def test_delete_notification_does_not_remove_database_record(self):
        notification = self.create_notification()

        delete_notification(self.user, notification.id)

        self.assertTrue(
            Notification.objects.filter(pk=notification.id).exists()
        )

    def test_delete_notification_is_idempotent(self):
        notification = self.create_notification()

        first_result = delete_notification(
            self.user,
            notification.id,
        )
        second_result = delete_notification(
            self.user,
            notification.id,
        )

        self.assertEqual(first_result.id, second_result.id)
        self.assertTrue(second_result.is_deleted)

    def test_user_cannot_delete_another_users_notification(self):
        notification = self.create_notification()

        with self.assertRaises(ValidationError):
            delete_notification(
                self.other_user,
                notification.id,
            )

        notification.refresh_from_db()
        self.assertFalse(notification.is_deleted)

    def test_deleted_notification_cannot_be_marked_as_read(self):
        notification = self.create_notification()

        delete_notification(self.user, notification.id)

        with self.assertRaises(ValidationError):
            mark_notification_as_read(
                self.user,
                notification.id,
            )

    def test_delete_nonexistent_notification_is_rejected(self):
        with self.assertRaises(ValidationError):
            delete_notification(
                self.user,
                uuid.uuid4(),
            )

    @patch(
        "apps.notifications.services.create_notification",
        side_effect=RuntimeError("Notification service failed."),
    )
    def test_create_notification_safely_swallows_failure(
        self,
        mock_create_notification,
    ):
        result = create_notification_safely()

        self.assertIsNone(result)
        mock_create_notification.assert_called_once_with()

