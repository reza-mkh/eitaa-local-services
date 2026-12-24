import uuid

from django.conf import settings
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q


class Offer(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "active", "فعال"
        WITHDRAWN = "withdrawn", "پس‌گرفته‌شده"
        SELECTED = "selected", "انتخاب‌شده"
        INACTIVE = "inactive", "غیرفعال"

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )
    service_request = models.ForeignKey(
        "requests.ServiceRequest",
        on_delete=models.PROTECT,
        related_name="offers",
    )
    specialist = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="offers",
    )
    amount = models.DecimalField(
        max_digits=14,
        decimal_places=0,
        null=True,
        blank=True,
        validators=[MinValueValidator(0)],
    )
    description = models.CharField(
        max_length=500,
        blank=True,
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.ACTIVE,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["service_request", "specialist"],
                condition=Q(status="active"),
                name="unique_active_offer_per_specialist_request",
            ),
        ]
        indexes = [
            models.Index(
                fields=["service_request", "status"],
                name="offer_request_status_idx",
            ),
            models.Index(
                fields=["specialist", "status"],
                name="offer_specialist_status_idx",
            ),
        ]

    def __str__(self):
        return f"{self.specialist} - {self.service_request_id}"
