import uuid
from .validators import (
    validate_request_image_dimensions,
    validate_request_image_format,
    validate_request_image_size,
)
from django.conf import settings
from django.db import models
from django.core.validators import MinValueValidator

class ServiceRequest(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "active", "Active"
        IN_CONVERSATION = "in_conversation", "In Conversation"
        PENDING_FINAL_AGREEMENT = (
            "pending_final_agreement",
            "Pending Final Agreement",
        )
        IN_PROGRESS = "in_progress", "In Progress"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )
    customer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="service_requests",
    )
    service = models.ForeignKey(
        "catalog.Service",
        on_delete=models.PROTECT,
        related_name="service_requests",
    )
    title = models.CharField(max_length=200)
    description = models.TextField()
    service_name_snapshot = models.CharField(max_length=150)
    customer_name_snapshot = models.CharField(max_length=150)
    status = models.CharField(
        max_length=30,
        choices=Status.choices,
        default=Status.ACTIVE,
    )
    assigned_specialist = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="assigned_service_requests",
        blank=True,
        null=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    execution_deadline = models.DateTimeField(
        blank=True,
        null=True,
    )
    deadline_extended = models.BooleanField(default=False)
    first_reminder_sent_at = models.DateTimeField(
        blank=True,
        null=True,
    )
    second_reminder_sent_at = models.DateTimeField(
        blank=True,
        null=True,
    )
    needs_resolution = models.BooleanField(default=False)
    idempotency_key = models.UUIDField()

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["customer", "idempotency_key"],
                name="unique_customer_request_idempotency_key",
            ),
        ]

    def __str__(self):
        return self.title

class RequestSpecialty(models.Model):
    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )
    service_request = models.ForeignKey(
        ServiceRequest,
        on_delete=models.CASCADE,
        related_name="specialties",
    )
    specialty = models.ForeignKey(
        "catalog.Specialty",
        on_delete=models.PROTECT,
        related_name="request_specialties",
    )
    specialty_name_snapshot = models.CharField(max_length=150)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["service_request", "specialty"],
                name="unique_request_specialty",
            ),
        ]

    def __str__(self):
        return self.specialty_name_snapshot
    
class RequestServiceArea(models.Model):
    class LocationType(models.TextChoices):
        COUNTRY = "country", "Country"
        PROVINCE = "province", "Province"
        COUNTY = "county", "County"
        CITY = "city", "City"
        NEIGHBORHOOD = "neighborhood", "Neighborhood"

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )
    service_request = models.ForeignKey(
        ServiceRequest,
        on_delete=models.CASCADE,
        related_name="service_areas",
    )
    location_type = models.CharField(
        max_length=20,
        choices=LocationType.choices,
    )
    location_id = models.UUIDField()
    location_name_snapshot = models.CharField(max_length=150)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=[
                    "service_request",
                    "location_type",
                    "location_id",
                ],
                name="unique_request_service_area",
            ),
        ]

    def __str__(self):
        return self.location_name_snapshot

class RequestStatusHistory(models.Model):
    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )
    service_request = models.ForeignKey(
        ServiceRequest,
        on_delete=models.CASCADE,
        related_name="status_history",
    )
    from_status = models.CharField(
        max_length=30,
        choices=ServiceRequest.Status.choices,
        blank=True,
        null=True,
    )
    to_status = models.CharField(
        max_length=30,
        choices=ServiceRequest.Status.choices,
    )
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="request_status_changes",
        blank=True,
        null=True,
    )
    reason = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        return f"{self.service_request} - {self.to_status}"

class RequestEditHistory(models.Model):
    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )
    service_request = models.ForeignKey(
        ServiceRequest,
        on_delete=models.CASCADE,
        related_name="edit_history",
    )
    changed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="request_edits",
        blank=True,
        null=True,
    )
    old_values = models.JSONField()
    new_values = models.JSONField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"Edit history - {self.service_request}"

class RequestResolutionHistory(models.Model):
    class Action(models.TextChoices):
        SERVICE_NOT_DONE = "service_not_done", "Service Not Done"
        REACTIVATED = "reactivated", "Reactivated"
        CANCELLED = "cancelled", "Cancelled"
        EXTENDED = "extended", "Deadline Extended"

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )
    service_request = models.ForeignKey(
        ServiceRequest,
        on_delete=models.CASCADE,
        related_name="resolution_history",
    )
    action = models.CharField(
        max_length=30,
        choices=Action.choices,
    )
    performed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="request_resolution_actions",
        blank=True,
        null=True,
    )
    reason = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.service_request} - {self.action}"

class RequestSpecialistPermission(models.Model):
    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )
    service_request = models.ForeignKey(
        ServiceRequest,
        on_delete=models.CASCADE,
        related_name="specialist_permissions",
    )
    specialist = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="request_permissions",
    )
    granted_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="granted_request_permissions",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["service_request", "specialist"],
                name="unique_request_specialist_permission",
            ),
        ]

    def __str__(self):
        return f"{self.service_request} - {self.specialist}"

class FinalAgreement(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        CONFIRMED = "confirmed", "Confirmed"
        REJECTED = "rejected", "Rejected"
        EXPIRED = "expired", "Expired"

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )
    service_request = models.ForeignKey(
        ServiceRequest,
        on_delete=models.CASCADE,
        related_name="final_agreements",
    )
    specialist = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="final_agreements",
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
    )
    requested_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    responded_at = models.DateTimeField(
        blank=True,
        null=True,
    )
    response_reason = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-requested_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["service_request"],
                condition=models.Q(status="pending"),
                name="unique_pending_final_agreement_per_request",
            ),
        ]

    def __str__(self):
        return f"{self.service_request} - {self.specialist} - {self.status}"

class RequestImage(models.Model):
    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )
    service_request = models.ForeignKey(
        ServiceRequest,
        on_delete=models.CASCADE,
        related_name="images",
    )
    image = models.ImageField(
        upload_to="request_images/%Y/%m/",
        validators=[
            validate_request_image_size,
            validate_request_image_format,
            validate_request_image_dimensions,
        ],
    )

    display_order = models.PositiveSmallIntegerField(
        validators=[MinValueValidator(0)],
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["display_order"]
        constraints = [
            models.UniqueConstraint(
                fields=["service_request", "display_order"],
                name="unique_request_image_order",
            ),
        ]

    def __str__(self):
        return f"Image {self.display_order} - {self.service_request}"
