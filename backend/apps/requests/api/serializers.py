from django.core.exceptions import ValidationError as DjangoValidationError

from rest_framework import serializers
from rest_framework.exceptions import ValidationError

from apps.requests.models import (
    FinalAgreement,
    RequestServiceArea,
    RequestSpecialty,
    RequestSpecialistPermission,
    ServiceRequest,
)
from apps.requests.services import create_service_request
from apps.requests.models import FinalAgreement
from apps.requests.services import (
    request_final_agreement,
    respond_to_final_agreement,
)

class RequestServiceAreaInputSerializer(serializers.Serializer):
    location_type = serializers.ChoiceField(
        choices=RequestServiceArea.LocationType.choices,
    )
    location_id = serializers.UUIDField()


class ServiceRequestCreateSerializer(serializers.Serializer):
    service_id = serializers.UUIDField()
    title = serializers.CharField(max_length=200)
    description = serializers.CharField()
    idempotency_key = serializers.UUIDField()
    service_areas = RequestServiceAreaInputSerializer(
        many=True,
        allow_empty=False,
    )

    def create(self, validated_data):
        customer = self.context["request"].user

        try:
            return create_service_request(
                customer=customer,
                service_id=validated_data["service_id"],
                title=validated_data["title"],
                description=validated_data["description"],
                service_areas=validated_data["service_areas"],
                idempotency_key=validated_data["idempotency_key"],
            )
        except DjangoValidationError as exc:
            if hasattr(exc, "message_dict"):
                raise ValidationError(exc.message_dict)

            raise ValidationError(exc.messages)


class RequestSpecialtyReadSerializer(serializers.ModelSerializer):
    class Meta:
        model = RequestSpecialty
        fields = ["specialty_name_snapshot"]


class RequestServiceAreaReadSerializer(serializers.ModelSerializer):
    class Meta:
        model = RequestServiceArea
        fields = [
            "location_type",
            "location_id",
            "location_name_snapshot",
        ]

class ServiceRequestReadSerializer(serializers.ModelSerializer):
    customer_id = serializers.UUIDField(read_only=True)

    specialties = RequestSpecialtyReadSerializer(
        many=True,
        read_only=True,
    )
    service_areas = RequestServiceAreaReadSerializer(
        many=True,
        read_only=True,
    )

    permitted_specialist_ids = serializers.SerializerMethodField()

    def get_permitted_specialist_ids(self, obj):
        request = self.context.get("request")

        if (
            not request
            or not request.user.is_authenticated
            or obj.customer_id != request.user.id
        ):
            return []

        return list(
            RequestSpecialistPermission.objects.filter(
                service_request=obj,
            ).values_list(
                "specialist_id",
                flat=True,
            )
        )

    class Meta:
        model = ServiceRequest
        fields = [
            "id",
            "customer_id",
            "service_name_snapshot",
            "customer_name_snapshot",
            "title",
            "description",
            "status",
            "specialties",
            "service_areas",
            "assigned_specialist",
            "permitted_specialist_ids",
            "created_at",
            "updated_at",
        ]
        
class FinalAgreementCreateSerializer(serializers.Serializer):
    service_request_id = serializers.UUIDField()
    specialist_id = serializers.UUIDField()

    def create(self, validated_data):
        try:
            return request_final_agreement(
                customer=self.context["request"].user,
                service_request_id=validated_data["service_request_id"],
                specialist_id=validated_data["specialist_id"],
            )
        except DjangoValidationError as exc:
            if hasattr(exc, "message_dict"):
                raise ValidationError(exc.message_dict)
            raise ValidationError(exc.messages)


class FinalAgreementResponseSerializer(serializers.Serializer):
    confirmed = serializers.BooleanField()
    reason = serializers.CharField(
        required=False,
        allow_blank=True,
        default="",
    )

    def save(self, **kwargs):
        try:
            return respond_to_final_agreement(
                specialist=self.context["request"].user,
                agreement_id=self.context["agreement_id"],
                confirmed=self.validated_data["confirmed"],
                reason=self.validated_data.get("reason", ""),
            )
        except DjangoValidationError as exc:
            if hasattr(exc, "message_dict"):
                raise ValidationError(exc.message_dict)
            raise ValidationError(exc.messages)


class FinalAgreementReadSerializer(serializers.ModelSerializer):
    service_request_title = serializers.CharField(
        source="service_request.title",
        read_only=True,
    )
    specialist_name = serializers.CharField(
        source="specialist.get_full_name",
        read_only=True,
    )

    class Meta:
        model = FinalAgreement
        fields = [
            "id",
            "service_request",
            "service_request_title",
            "specialist",
            "specialist_name",
            "status",
            "requested_at",
            "expires_at",
            "responded_at",
            "response_reason",
        ]
        read_only_fields = fields