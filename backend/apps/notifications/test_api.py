from django.urls import reverse

from rest_framework import status
from rest_framework.test import APITestCase, APIClient

from apps.accounts.models import User
from apps.notifications.models import Notification
from datetime import timedelta
from django.utils import timezone


class NotificationAPITests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            eitaa_user_id="notification-api-user-1",
        )
        self.other_user = User.objects.create_user(
            eitaa_user_id="notification-api-user-2",
        )

        self.client = APIClient()

        self.list_url = reverse(
            "notifications:notification-list",
        )

        self.client.force_authenticate(user=self.user)

    def create_notification(
        self,
        user=None,
        is_read=False,
        is_deleted=False,
        is_archived=False,
    ):
        return Notification.objects.create(
            user=user or self.user,
            title="Test notification",
            message="Test message",
            event_type=Notification.EventType.NEW_OFFER,
            is_read=is_read,
            is_deleted=is_deleted,
            is_archived=is_archived,
        )

    def test_user_can_list_own_notifications(self):
        own_notification = self.create_notification()

        self.create_notification(user=self.other_user)

        response = self.client.get(self.list_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(
            str(response.data[0]["id"]),
            str(own_notification.id),
        )

    def test_deleted_and_archived_notifications_are_hidden(self):
        visible = self.create_notification()
        self.create_notification(is_deleted=True)
        self.create_notification(is_archived=True)

        response = self.client.get(self.list_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(
            str(response.data[0]["id"]),
            str(visible.id),
        )

    def test_user_can_filter_unread_notifications(self):
        unread = self.create_notification()
        self.create_notification(is_read=True)

        response = self.client.get(
            self.list_url,
            {"is_read": "false"},
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(
            str(response.data[0]["id"]),
            str(unread.id),
        )

    def test_user_can_filter_read_notifications(self):
        read = self.create_notification(is_read=True)
        self.create_notification()

        response = self.client.get(
            self.list_url,
            {"is_read": "true"},
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(
            str(response.data[0]["id"]),
            str(read.id),
        )

    def test_invalid_read_filter_returns_bad_request(self):
        response = self.client.get(
            self.list_url,
            {"is_read": "invalid"},
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_user_can_mark_notification_as_read(self):
        notification = self.create_notification()

        response = self.client.post(
            reverse(
                "notifications:notification-action",
                kwargs={"notification_id": notification.id},
            ),
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)

        notification.refresh_from_db()

        self.assertTrue(notification.is_read)
        self.assertIsNotNone(notification.read_at)

    def test_marking_notification_as_read_twice_is_allowed(self):
        notification = self.create_notification()

        url = reverse(
            "notifications:notification-action",
            kwargs={"notification_id": notification.id},
        )

        first_response = self.client.post(url)
        notification.refresh_from_db()
        original_read_at = notification.read_at

        second_response = self.client.post(url)

        notification.refresh_from_db()

        self.assertEqual(
            first_response.status_code,
            status.HTTP_200_OK,
        )
        self.assertEqual(
            second_response.status_code,
            status.HTTP_200_OK,
        )
        self.assertEqual(notification.read_at, original_read_at)

    def test_user_cannot_read_another_users_notification(self):
        notification = self.create_notification(
            user=self.other_user,
        )

        response = self.client.post(
            reverse(
                "notifications:notification-action",
                kwargs={"notification_id": notification.id},
            ),
        )

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

        notification.refresh_from_db()
        self.assertFalse(notification.is_read)

    def test_user_can_delete_own_notification(self):
        notification = self.create_notification()

        response = self.client.delete(
            reverse(
                "notifications:notification-action",
                kwargs={"notification_id": notification.id},
            ),
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_204_NO_CONTENT,
        )

        notification.refresh_from_db()
        self.assertTrue(notification.is_deleted)

    def test_deleted_notification_is_not_visible_in_list(self):
        notification = self.create_notification()

        self.client.delete(
            reverse(
                "notifications:notification-action",
                kwargs={"notification_id": notification.id},
            ),
        )

        response = self.client.get(self.list_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 0)

    def test_user_cannot_delete_another_users_notification(self):
        notification = self.create_notification(
            user=self.other_user,
        )

        response = self.client.delete(
            reverse(
                "notifications:notification-action",
                kwargs={"notification_id": notification.id},
            ),
        )

        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

        notification.refresh_from_db()
        self.assertFalse(notification.is_deleted)

    def test_unauthenticated_user_cannot_access_notifications(self):
        self.client.force_authenticate(user=None)

        get_response = self.client.get(self.list_url)

        self.assertEqual(
            get_response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

        notification = self.create_notification()

        action_url = reverse(
            "notifications:notification-action",
            kwargs={"notification_id": notification.id},
        )

        post_response = self.client.post(action_url)

        self.assertEqual(
            post_response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

        delete_response = self.client.delete(action_url)

        self.assertEqual(
            delete_response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_notifications_are_ordered_newest_first(self):
        older = self.create_notification()
        newer = self.create_notification()

        now = timezone.now()

        Notification.objects.filter(pk=older.id).update(
            created_at=now - timedelta(minutes=2),
        )
        Notification.objects.filter(pk=newer.id).update(
            created_at=now - timedelta(minutes=1),
        )

        response = self.client.get(self.list_url)

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 2)

        self.assertEqual(
            str(response.data[0]["id"]),
            str(newer.id),
        )
        self.assertEqual(
            str(response.data[1]["id"]),
            str(older.id),
        )