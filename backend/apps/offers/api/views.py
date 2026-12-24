from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import Q
from rest_framework import status
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import UserRole
from apps.offers.models import Offer
from apps.requests.models import ServiceRequest

from .serializers import (
    OfferCreateSerializer,
    OfferReadSerializer,
    OfferUpdateSerializer,
)
from apps.offers.services import (
    select_offer_and_request_conversation,
    withdraw_offer,
)

class OfferListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        roles = set(
            UserRole.objects.filter(
                user=request.user,
            ).values_list("role", flat=True)
        )
        
        queryset = Offer.objects.select_related(
            "service_request",
            "specialist",
        )

        filters = Q()

        if request.user.roles.filter(role=UserRole.Role.CUSTOMER,).exists():
            filters |= Q(service_request__customer=request.user)

        if request.user.roles.filter(role=UserRole.Role.SPECIALIST,).exists():
            filters |= Q(
                specialist=request.user,
                status__in=[
                    Offer.Status.ACTIVE,
                    Offer.Status.SELECTED,
                ],
            )

        if not filters:
            raise PermissionDenied

        queryset = queryset.filter(filters).distinct()

        return Response(
            OfferReadSerializer(queryset, many=True).data
        )

    def post(self, request):
        serializer = OfferCreateSerializer(
            data=request.data,
            context={"request": request},
        )
        serializer.is_valid(raise_exception=True)

        try:
            offer = serializer.save()
        except DjangoValidationError as exc:
            if hasattr(exc, "message_dict"):
                raise ValidationError(exc.message_dict)
            raise ValidationError(exc.messages)

        return Response(
            OfferReadSerializer(offer).data,
            status=status.HTTP_201_CREATED,
        )


class OfferDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def get_offer(self, offer_id):
        try:
            return Offer.objects.select_related(
                "service_request",
                "specialist",
            ).get(pk=offer_id)
        except Offer.DoesNotExist:
            raise NotFound("Offer does not exist.")

    def put(self, request, offer_id):
        offer = self.get_offer(offer_id)

        if offer.specialist_id != request.user.id:
            raise PermissionDenied("You cannot edit another specialist's offer.")

        serializer = OfferUpdateSerializer(
            offer,
            data=request.data,
            context={"request": request},
        )
        serializer.is_valid(raise_exception=True)

        try:
            offer = serializer.save()
        except DjangoValidationError as exc:
            if hasattr(exc, "message_dict"):
                raise ValidationError(exc.message_dict)
            raise ValidationError(exc.messages)

        return Response(OfferReadSerializer(offer).data)

    def delete(self, request, offer_id):
        offer = self.get_offer(offer_id)

        if offer.specialist_id != request.user.id:
            raise PermissionDenied(
                "You cannot withdraw another specialist's offer."
            )

        try:
            offer = withdraw_offer(
                offer_id=offer.id,
                specialist=request.user,
            )
        except DjangoValidationError as exc:
            if hasattr(exc, "message_dict"):
                raise ValidationError(exc.message_dict)
            raise ValidationError(exc.messages)

        return Response(
            OfferReadSerializer(offer).data,
            status=status.HTTP_200_OK,
        )

class OfferSelectionView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, offer_id):
        try:
            offer, conversation = select_offer_and_request_conversation(
                offer_id=offer_id,
                customer=request.user,
            )
        except DjangoValidationError as exc:
            if hasattr(exc, "message_dict"):
                raise ValidationError(exc.message_dict)
            raise ValidationError(exc.messages)

        return Response(
            {
                "offer": OfferReadSerializer(offer).data,
                "conversation": {
                    "id": str(conversation.id),
                    "service_request": str(conversation.service_request_id),
                    "specialist": str(conversation.specialist_id),
                    "status": conversation.status,
                },
            },
            status=status.HTTP_201_CREATED,
        )