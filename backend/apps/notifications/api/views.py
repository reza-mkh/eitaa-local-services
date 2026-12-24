from django.core.exceptions import ValidationError as DjangoValidationError

from rest_framework import status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.notifications.models import Notification
from apps.notifications.services import (
    mark_notification_as_read,
    delete_notification,
)

from .serializers import NotificationReadSerializer


def handle_service_validation_error(exc):
    if hasattr(exc, "message_dict"):
        raise ValidationError(exc.message_dict)

    raise ValidationError(exc.messages)


class NotificationListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        queryset = Notification.objects.filter(
            user=request.user,
            is_deleted=False,
            is_archived=False,
        )

        is_read = request.query_params.get("is_read")

        if is_read is not None:
            if is_read not in ("true", "false"):
                raise ValidationError({
                    "is_read": "Value must be true or false."
                })

            queryset = queryset.filter(
                is_read=(is_read == "true"),
            )

        serializer = NotificationReadSerializer(
            queryset,
            many=True,
        )

        return Response(serializer.data)


class NotificationActionView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, notification_id):
        notification_exists = Notification.objects.filter(
            pk=notification_id,
            user=request.user,
            is_deleted=False,
        ).exists()

        if not notification_exists:
            raise NotFound("Notification does not exist.")

        try:
            notification = mark_notification_as_read(
                user=request.user,
                notification_id=notification_id,
            )
        except DjangoValidationError as exc:
            handle_service_validation_error(exc)

        return Response(
            NotificationReadSerializer(notification).data,
            status=status.HTTP_200_OK,
        )

    def delete(self, request, notification_id):
        notification_exists = Notification.objects.filter(
            pk=notification_id,
            user=request.user,
        ).exists()

        if not notification_exists:
            raise NotFound("Notification does not exist.")

        try:
            delete_notification(
                user=request.user,
                notification_id=notification_id,
            )
        except DjangoValidationError as exc:
            handle_service_validation_error(exc)

        return Response(
            status=status.HTTP_204_NO_CONTENT,
        )