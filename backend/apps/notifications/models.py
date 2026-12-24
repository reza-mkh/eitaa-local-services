
import uuid

from django.conf import settings
from django.core.validators import MaxValueValidator
from django.db import models
from django.db.models import Q


class Notification(models.Model):
    class EventType(models.TextChoices):
        NEW_OFFER = "new_offer", "پیشنهاد جدید"
        OFFER_SELECTED = "offer_selected", "انتخاب پیشنهاد"
        CONVERSATION_REQUESTED = "conversation_requested", "درخواست گفت‌وگو"
        CONVERSATION_APPROVED = "conversation_approved", "تأیید گفت‌وگو"
        CONVERSATION_REJECTED = "conversation_rejected", "رد گفت‌وگو"
        CONVERSATION_CLOSED = "conversation_closed", "خاتمه گفت‌وگو"
        FINAL_AGREEMENT_REQUESTED = (
            "final_agreement_requested",
            "درخواست توافق نهایی",
        )
        FINAL_AGREEMENT_CONFIRMED = (
            "final_agreement_confirmed",
            "تأیید توافق نهایی",
        )
        FINAL_AGREEMENT_REJECTED = (
            "final_agreement_rejected",
            "رد توافق نهایی",
        )
        FINAL_AGREEMENT_EXPIRED = (
            "final_agreement_expired",
            "انقضای توافق نهایی",
        )
        REQUEST_REACTIVATED = "request_reactivated", "فعال‌سازی مجدد درخواست"
        REQUEST_COMPLETED = "request_completed", "پایان درخواست"
        REQUEST_CANCELLED = "request_cancelled", "لغو درخواست"
        RESOLUTION_REMINDER = "resolution_reminder", "یادآوری تعیین تکلیف"
        SUPPORT_REPLIED = "support_replied", "پاسخ پشتیبانی"

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notifications",
    )
    title = models.CharField(max_length=200)
    message = models.TextField()
    event_type = models.CharField(
        max_length=40,
        choices=EventType.choices,
    )
    is_read = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    read_at = models.DateTimeField(
        null=True,
        blank=True,
    )
    related_object_type = models.CharField(
        max_length=50,
        blank=True,
    )
    related_object_id = models.UUIDField(
        null=True,
        blank=True,
    )
    deduplication_key = models.CharField(
        max_length=255,
        null=True,
        blank=True,
    )
    is_deleted = models.BooleanField(default=False)
    is_archived = models.BooleanField(default=False)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["user", "deduplication_key"],
                condition=Q(deduplication_key__isnull=False),
                name="unique_notification_user_dedupe",
            ),
        ]
        indexes = [
            models.Index(
                fields=["user", "is_read", "-created_at"],
                name="notif_user_read_date_idx",
            ),
            models.Index(
                fields=["user", "is_deleted", "is_archived"],
                name="notif_user_visibility_idx",
            ),
        ]

    def __str__(self):
        return f"{self.user} - {self.title}"


class UserNotificationPreference(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notification_preference",
    )
    normal_notifications_enabled = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Notification preferences: {self.user}"


class NotificationDelivery(models.Model):
    class Channel(models.TextChoices):
        EITAA_DIRECT = "eitaa_direct", "پیام مستقیم ایتا"

    class Status(models.TextChoices):
        PENDING = "pending", "در انتظار ارسال"
        SENT = "sent", "ارسال‌شده"
        FAILED = "failed", "ناموفق"
        SKIPPED = "skipped", "صرف‌نظرشده"

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )
    notification = models.OneToOneField(
        Notification,
        on_delete=models.CASCADE,
        related_name="delivery",
    )
    channel = models.CharField(
        max_length=30,
        choices=Channel.choices,
        default=Channel.EITAA_DIRECT,
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
    )
    attempt_count = models.PositiveSmallIntegerField(
        default=0,
        validators=[MaxValueValidator(3)],
    )
    last_attempt_at = models.DateTimeField(
        null=True,
        blank=True,
    )
    sent_at = models.DateTimeField(
        null=True,
        blank=True,
    )
    error_message = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [
            models.Index(
                fields=["status", "created_at"],
                name="notif_delivery_status_idx",
            ),
        ]

    def __str__(self):
        return f"{self.notification_id} - {self.status}"

