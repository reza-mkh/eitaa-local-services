import uuid

from django.db import models


class Country(models.Model):
    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )
    name = models.CharField(max_length=150)
    code = models.CharField(
        max_length=10,
        unique=True,
        blank=True,
        null=True,
    )
    is_active = models.BooleanField(default=True)
    display_order = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["display_order", "name"]
        constraints = [
            models.UniqueConstraint(
                fields=["name"],
                condition=models.Q(is_active=True),
                name="unique_active_country_name",
            ),
        ]

    def __str__(self):
        return self.name

class Province(models.Model):
    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )
    country = models.ForeignKey(
        Country,
        on_delete=models.PROTECT,
        related_name="provinces",
    )
    name = models.CharField(max_length=150)
    code = models.CharField(
        max_length=20,
        blank=True,
        null=True,
    )
    source_id = models.PositiveBigIntegerField(
        unique=True,
        null=True,
        blank=True,
    )
    is_active = models.BooleanField(default=True)
    display_order = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["display_order", "name"]
        constraints = [
            models.UniqueConstraint(
                fields=["country", "name"],
                condition=models.Q(is_active=True),
                name="unique_active_province_name_per_country",
            ),
        ]

    def __str__(self):
        return f"{self.name} - {self.country.name}"

class County(models.Model):
    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )
    province = models.ForeignKey(
        Province,
        on_delete=models.PROTECT,
        related_name="counties",
    )
    name = models.CharField(max_length=150)
    code = models.CharField(
        max_length=20,
        blank=True,
        null=True,
    )
    source_id = models.PositiveBigIntegerField(
        unique=True,
        null=True,
        blank=True,
    )
    is_active = models.BooleanField(default=True)
    display_order = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["display_order", "name"]
        constraints = [
            models.UniqueConstraint(
                fields=["province", "name"],
                condition=models.Q(is_active=True),
                name="unique_active_county_name_per_province",
            ),
        ]

    def __str__(self):
        return f"{self.name} - {self.province.name}"


class City(models.Model):
    class Type(models.TextChoices):
        CITY = "CITY", "شهر"
        VILLAGE = "VILLAGE", "آبادی"

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )
    county = models.ForeignKey(
        County,
        on_delete=models.PROTECT,
        related_name="cities",
    )
    name = models.CharField(max_length=150)
    type = models.CharField(
        max_length=10,
        choices=Type.choices,
        null=True,
        blank=True,
    )
    display_name = models.CharField(
        max_length=300,
        blank=True,
        default="",
    )
    source_id = models.PositiveBigIntegerField(
        unique=True,
        null=True,
        blank=True,
    )
    code = models.CharField(
        max_length=20,
        unique=True,
        blank=True,
        null=True,
    )
    is_active = models.BooleanField(default=True)
    display_order = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["display_order", "name"]

    def __str__(self):
        return f"{self.name} - {self.county.name}"

class Neighborhood(models.Model):
    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )
    city = models.ForeignKey(
        City,
        on_delete=models.PROTECT,
        related_name="neighborhoods",
    )
    name = models.CharField(max_length=150)
    code = models.CharField(
        max_length=20,
        blank=True,
        null=True,
    )
    is_active = models.BooleanField(default=True)
    display_order = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["display_order", "name"]
        constraints = [
            models.UniqueConstraint(
                fields=["city", "name"],
                condition=models.Q(is_active=True),
                name="unique_active_neighborhood_name_per_city",
            ),
        ]

    def __str__(self):
        return f"{self.name} - {self.city.name}"
