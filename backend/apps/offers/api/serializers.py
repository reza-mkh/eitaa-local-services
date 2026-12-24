from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers
from rest_framework.exceptions import ValidationError

from apps.offers.models import Offer
from apps.offers.services import (
    create_offer,
    update_offer,
    withdraw_offer,
)


class OfferCreateSerializer(serializers.Serializer):
    service_request_id = serializers.UUIDField()
    amount = serializers.DecimalField(
        max_digits=14,
        decimal_places=0,
        min_value=0,
        required=False,
        allow_null=True,
    )
    description = serializers.CharField(
        max_length=500,
        required=False,
        allow_blank=True,
    )

    def create(self, validated_data):
        try:
            return create_offer(
                specialist=self.context["request"].user,
                service_request_id=validated_data["service_request_id"],
                amount=validated_data.get("amount"),
                description=validated_data.get("description", ""),
            )
        except DjangoValidationError as exc:
            if hasattr(exc, "message_dict"):
                raise ValidationError(exc.message_dict)
            raise ValidationError(exc.messages)


class OfferUpdateSerializer(serializers.Serializer):
    amount = serializers.DecimalField(
        max_digits=14,
        decimal_places=0,
        min_value=0,
        required=True,
        allow_null=True,
    )
    description = serializers.CharField(
        max_length=500,
        required=True,
        allow_blank=True,
    )

    def update(self, instance, validated_data):
        try:
            return update_offer(
                offer_id=instance.id,
                specialist=self.context["request"].user,
                amount=validated_data["amount"],
                description=validated_data["description"],
            )
        except DjangoValidationError as exc:
            if hasattr(exc, "message_dict"):
                raise ValidationError(exc.message_dict)
            raise ValidationError(exc.messages)


class OfferReadSerializer(serializers.ModelSerializer):
    specialist_name = serializers.CharField(
        source="specialist.get_full_name",
        read_only=True,
    )

    class Meta:
        model = Offer
        fields = [
            "id",
            "service_request",
            "specialist",
            "specialist_name",
            "amount",
            "description",
            "status",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields