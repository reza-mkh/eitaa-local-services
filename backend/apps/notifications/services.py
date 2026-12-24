
from django.apps import apps
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone
from uuid import UUID 
from apps.notifications.models import (
    Notification,
    NotificationDelivery,
    UserNotificationPreference,
)
import logging

logger = logging.getLogger(__name__)

MAX_READ_NOTIFICATIONS = 10


def _validate_user(user):
    if not user or not user.is_authenticated:
        raise ValidationError("Authentication is required.")

    if not user.is_active:
        raise ValidationError("Your account is inactive.")


def _validate_notification_data(title, message, event_type, deduplication_key):
    if not isinstance(title, str) or not title.strip():
        raise ValidationError("Notification title is required.")

    title = title.strip()

    if len(title) > 200:
        raise ValidationError("Notification title cannot exceed 200 characters.")

    if not isinstance(message, str) or not message.strip():
        raise ValidationError("Notification message is required.")

    if not isinstance(event_type, str) or event_type not in Notification.EventType.values:
        raise ValidationError("Invalid notification event type.")

    if deduplication_key is not None:
        if not isinstance(deduplication_key, str) or not deduplication_key.strip():
            raise ValidationError("Invalid deduplication key.")

        deduplication_key = deduplication_key.strip()

        if len(deduplication_key) > 255:
            raise ValidationError("Deduplication key cannot exceed 255 characters.")

    return title, message.strip(), deduplication_key


def _validate_related_object(related_object):
    if related_object is None:
        return "", None

    if related_object._state.adding:
        raise ValidationError("Related object must be saved.")

    try:
        related_object_id = UUID(str(related_object.pk))
    except (TypeError, ValueError, AttributeError):
        raise ValidationError(
            "Related object must have a UUID primary key."
        )

    return related_object._meta.label_lower, related_object_id



def _archive_excess_read_notifications(user):
    excess_ids = list(
        Notification.objects.filter(
            user=user,
            is_read=True,
            is_deleted=False,
            is_archived=False,
        )
        .order_by("-created_at", "-id")
        .values_list("id", flat=True)[MAX_READ_NOTIFICATIONS:]
    )

    if excess_ids:
        Notification.objects.filter(
            user=user,
            id__in=excess_ids,
        ).update(is_archived=True)


@transaction.atomic
def create_notification(
    user,
    title,
    message,
    event_type,
    *,
    is_essential=False,
    related_object=None,
    deduplication_key=None,
    direct_delivery_allowed=False,
):
    _validate_user(user)

    if not isinstance(is_essential, bool):
        raise ValidationError("is_essential must be a boolean.")

    if not isinstance(direct_delivery_allowed, bool):
        raise ValidationError("direct_delivery_allowed must be a boolean.")

    title, message, deduplication_key = _validate_notification_data(
        title,
        message,
        event_type,
        deduplication_key,
    )

    related_object_type, related_object_id = _validate_related_object(
        related_object,
    )

    User = get_user_model()

    # Locking the user serializes notification creation for this user.
    locked_user = User.objects.select_for_update().get(pk=user.pk)

    if deduplication_key:
        existing = Notification.objects.filter(
            user=locked_user,
            deduplication_key=deduplication_key,
        ).first()

        if existing:
            return existing

    preference, _ = UserNotificationPreference.objects.get_or_create(
        user=locked_user,
    )

    if not is_essential and not preference.normal_notifications_enabled:
        return None

    try:
        with transaction.atomic():
            notification = Notification.objects.create(
                user=locked_user,
                title=title,
                message=message,
                event_type=event_type,
                related_object_type=related_object_type,
                related_object_id=related_object_id,
                deduplication_key=deduplication_key,
            )
    except IntegrityError:
        if deduplication_key:
            existing = Notification.objects.filter(
                user=locked_user,
                deduplication_key=deduplication_key,
            ).first()

            if existing:
                return existing

        raise

    NotificationDelivery.objects.create(
        notification=notification,
        status=(
            NotificationDelivery.Status.PENDING
            if direct_delivery_allowed
            else NotificationDelivery.Status.SKIPPED
        ),
    )

    return notification


@transaction.atomic
def mark_notification_as_read(user, notification_id):
    _validate_user(user)

    User = get_user_model()
    locked_user = User.objects.select_for_update().get(pk=user.pk)

    try:
        notification = Notification.objects.select_for_update().get(
            pk=notification_id,
            user=locked_user,
            is_deleted=False,
        )
    except Notification.DoesNotExist:
        raise ValidationError("Notification does not exist.")

    if not notification.is_read:
        notification.is_read = True
        notification.read_at = timezone.now()
        notification.save(update_fields=["is_read", "read_at"])

    _archive_excess_read_notifications(locked_user)

    return notification


@transaction.atomic
def delete_notification(user, notification_id):
    _validate_user(user)

    User = get_user_model()
    locked_user = User.objects.select_for_update().get(pk=user.pk)

    try:
        notification = Notification.objects.select_for_update().get(
            pk=notification_id,
            user=locked_user,
        )
    except Notification.DoesNotExist:
        raise ValidationError("Notification does not exist.")

    if not notification.is_deleted:
        notification.is_deleted = True
        notification.save(update_fields=["is_deleted"])

    return notification

def create_notification_safely(*args, **kwargs):
    """
    Create a notification without allowing notification failures
    to interrupt the main business operation.
    """
    try:
        return create_notification(*args, **kwargs)
    except Exception:
        logger.exception("Failed to create notification.")
        return None