from rest_framework import serializers

from apps.notifications.models import Notification


class NotificationReadSerializer(serializers.ModelSerializer):
    class Meta:
        model = Notification
        fields = [
            "id",
            "title",
            "message",
            "event_type",
            "is_read",
            "created_at",
            "read_at",
            "related_object_type",
            "related_object_id",
        ]
        read_only_fields = fields