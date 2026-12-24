from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import Q

from rest_framework import status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.conversations.models import Conversation
from apps.conversations.services import (
    approve_conversation,
    close_conversation,
    reject_conversation,
)

from .serializers import (
    ConversationCreateSerializer,
    ConversationReadSerializer,
    ConversationReasonSerializer,
)


def handle_service_validation_error(exc):
    if hasattr(exc, "message_dict"):
        raise ValidationError(exc.message_dict)
    raise ValidationError(exc.messages)


class ConversationListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        queryset = Conversation.objects.filter(
            Q(service_request__customer=request.user)
            | Q(specialist=request.user)
        ).select_related(
            "service_request",
            "specialist",
            "requested_by",
            "closed_by",
        )

        serializer = ConversationReadSerializer(
            queryset,
            many=True,
        )

        return Response(serializer.data)

    def post(self, request):
        serializer = ConversationCreateSerializer(
            data=request.data,
            context={"request": request},
        )
        serializer.is_valid(raise_exception=True)

        conversation = serializer.save()

        return Response(
            ConversationReadSerializer(conversation).data,
            status=status.HTTP_201_CREATED,
        )


class ConversationActionView(APIView):
    permission_classes = [IsAuthenticated]

    def get_conversation(self, request, conversation_id):
        try:
            return Conversation.objects.select_related(
                "service_request",
                "specialist",
                "requested_by",
                "closed_by",
            ).get(
                Q(service_request__customer=request.user)
                | Q(specialist=request.user),
                pk=conversation_id,
            )
        except Conversation.DoesNotExist:
            raise NotFound("Conversation does not exist.")

    def post(self, request, conversation_id, action):
        conversation = self.get_conversation(
            request,
            conversation_id,
        )

        if action == "approve":
            try:
                conversation = approve_conversation(
                    conversation_id=conversation.id,
                    responder=request.user,
                )
            except DjangoValidationError as exc:
                handle_service_validation_error(exc)

        elif action == "reject":
            serializer = ConversationReasonSerializer(
                data=request.data,
            )
            serializer.is_valid(raise_exception=True)

            try:
                conversation = reject_conversation(
                    conversation_id=conversation.id,
                    responder=request.user,
                    reason=serializer.validated_data.get("reason", ""),
                )
            except DjangoValidationError as exc:
                handle_service_validation_error(exc)

        elif action == "close":
            serializer = ConversationReasonSerializer(
                data=request.data,
            )
            serializer.is_valid(raise_exception=True)

            try:
                conversation = close_conversation(
                    conversation_id=conversation.id,
                    closed_by=request.user,
                    reason=serializer.validated_data.get("reason", ""),
                )
            except DjangoValidationError as exc:
                handle_service_validation_error(exc)

        else:
            raise NotFound("Conversation action does not exist.")

        return Response(
            ConversationReadSerializer(conversation).data,
            status=status.HTTP_200_OK,
        )