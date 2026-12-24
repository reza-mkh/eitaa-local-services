from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers
from rest_framework.exceptions import ValidationError

from apps.conversations.models import Conversation
from apps.conversations.services import request_conversation


class ConversationCreateSerializer(serializers.Serializer):
    service_request_id = serializers.UUIDField()
    specialist_id = serializers.UUIDField()

    def create(self, validated_data):
        try:
            return request_conversation(
                requested_by=self.context["request"].user,
                service_request_id=validated_data["service_request_id"],
                specialist_id=validated_data["specialist_id"],
            )
        except DjangoValidationError as exc:
            if hasattr(exc, "message_dict"):
                raise ValidationError(exc.message_dict)
            raise ValidationError(exc.messages)


class ConversationReasonSerializer(serializers.Serializer):
    reason = serializers.CharField(
        required=False,
        allow_blank=True,
    )


class ConversationReadSerializer(serializers.ModelSerializer):
    service_request_title = serializers.CharField(
        source="service_request.title",
        read_only=True,
    )
    specialist_name = serializers.CharField(
        source="specialist.get_full_name",
        read_only=True,
    )
    requested_by_name = serializers.CharField(
        source="requested_by.get_full_name",
        read_only=True,
    )

    class Meta:
        model = Conversation
        fields = [
            "id",
            "service_request",
            "service_request_title",
            "specialist",
            "specialist_name",
            "requested_by",
            "requested_by_name",
            "status",
            "requested_at",
            "responded_at",
            "response_reason",
            "closed_at",
            "closed_by",
            "close_reason",
            "updated_at",
        ]
        read_only_fields = fields