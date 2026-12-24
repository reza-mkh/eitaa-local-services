import uuid

from django.conf import settings
from django.db import models
from django.db.models import Q


class Conversation(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "در انتظار تأیید"
        ACTIVE = "active", "فعال"
        REJECTED = "rejected", "ردشده"
        CLOSED = "closed", "خاتمه‌یافته"

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )
    service_request = models.ForeignKey(
        "requests.ServiceRequest",
        on_delete=models.PROTECT,
        related_name="conversations",
    )
    specialist = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="conversations",
    )
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="initiated_conversations",
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
    )
    requested_at = models.DateTimeField(auto_now_add=True)
    responded_at = models.DateTimeField(
        null=True,
        blank=True,
    )
    response_reason = models.TextField(
        blank=True,
    )
    closed_at = models.DateTimeField(
        null=True,
        blank=True,
    )
    closed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="closed_conversations",
        null=True,
        blank=True,
    )
    close_reason = models.TextField(
        blank=True,
    )
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-requested_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["service_request", "specialist"],
                condition=Q(status__in=["pending", "active"]),
                name="unique_open_conversation_per_specialist_request",
            ),
        ]
        indexes = [
            models.Index(
                fields=["service_request", "status"],
                name="conv_request_status_idx",
            ),
            models.Index(
                fields=["specialist", "status"],
                name="conv_specialist_status_idx",
            ),
        ]

    def __str__(self):
        return f"{self.specialist} - {self.service_request_id}"
