from django.conf import settings
from django.db import models
import uuid

class SpecialistProfile(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="specialist_profile",
    )
    work_experience = models.TextField(blank=True)
    is_accepting_requests = models.BooleanField(default=True)
    accept_out_of_area_requests = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"Specialist profile - {self.user}"

class SpecialistSpecialty(models.Model):
    profile = models.ForeignKey(
        SpecialistProfile,
        on_delete=models.CASCADE,
        related_name="specialties",
    )
    specialty = models.ForeignKey(
        "catalog.Specialty",
        on_delete=models.PROTECT,
        related_name="specialist_profiles",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["profile", "specialty"],
                name="unique_specialist_profile_specialty",
            ),
        ]

    def __str__(self):
        return f"{self.profile.user} - {self.specialty.name}"

class SpecialistServiceArea(models.Model):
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
    profile = models.ForeignKey(
        SpecialistProfile,
        on_delete=models.CASCADE,
        related_name="service_areas",
    )
    location_type = models.CharField(
        max_length=20,
        choices=LocationType.choices,
    )
    location_id = models.UUIDField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["profile", "location_type", "location_id"],
                name="unique_specialist_service_area",
            ),
        ]

    def __str__(self):
        return (
            f"{self.profile.user} - "
            f"{self.location_type}: {self.location_id}"
        )
