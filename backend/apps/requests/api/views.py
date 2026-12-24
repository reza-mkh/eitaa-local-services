import mimetypes
from pathlib import Path

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import Q
from django.http import FileResponse

from rest_framework import serializers, status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import UserRole
from apps.profiles.services import find_matching_specialists
from apps.requests.models import ServiceRequest
from apps.requests.services import get_request_image_file, complete_service_request,cancel_service_request, grant_specialist_permission

from .serializers import (
    ServiceRequestCreateSerializer,
    ServiceRequestReadSerializer,
)
from django.db.models import Q
from rest_framework.exceptions import NotFound
from apps.requests.models import FinalAgreement
from .serializers import (
    FinalAgreementCreateSerializer,
    FinalAgreementReadSerializer,
    FinalAgreementResponseSerializer,
)

class ServiceRequestListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        user_roles = set(
            UserRole.objects.filter(
                user=request.user,
            ).values_list("role", flat=True)
        )

        if not user_roles.intersection({
            UserRole.Role.CUSTOMER,
            UserRole.Role.SPECIALIST,
        }):
            return Response(
                {"detail": "A customer or specialist role is required."},
                status=status.HTTP_403_FORBIDDEN,
            )

        filters = Q()

        if UserRole.Role.CUSTOMER in user_roles:
            filters |= Q(customer=request.user)

        if UserRole.Role.SPECIALIST in user_roles:
            matching_request_ids = []

            candidates = (
                ServiceRequest.objects.filter(
                    status=ServiceRequest.Status.ACTIVE,
                )
                .prefetch_related(
                    "specialties",
                    "service_areas",
                )
            )

            for service_request in candidates:
                matching_profiles = find_matching_specialists(
                    service_request,
                )

                if any(
                    profile.user_id == request.user.id
                    for profile in matching_profiles
                ):
                    matching_request_ids.append(service_request.id)

            filters |= Q(pk__in=matching_request_ids)

        queryset = (
            ServiceRequest.objects.filter(filters)
            .select_related(
                "customer",
                "service",
                "assigned_specialist",
            )
            .prefetch_related(
                "specialties",
                "service_areas",
            )
            .distinct()
        )

        serializer = ServiceRequestReadSerializer(
            queryset,
            many=True,
        )

        return Response(serializer.data)

    def post(self, request):
        serializer = ServiceRequestCreateSerializer(
            data=request.data,
            context={"request": request},
        )

        serializer.is_valid(raise_exception=True)

        try:
            service_request = serializer.save()
        except ValidationError:
            raise

        response_serializer = ServiceRequestReadSerializer(
            service_request,
        )

        return Response(
            response_serializer.data,
            status=status.HTTP_201_CREATED,
        )


class RequestImageView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request, image_id):
        try:
            image = get_request_image_file(
                request.user,
                image_id,
            )
        except DjangoValidationError:
            raise NotFound("The requested image does not exist.")

        image.open("rb")

        content_type, _ = mimetypes.guess_type(
            Path(image.name).name,
        )

        response = FileResponse(
            image,
            content_type=content_type or "application/octet-stream",
        )

        response["Content-Disposition"] = (
            f'inline; filename="{Path(image.name).name}"'
        )
        response["Cache-Control"] = "private, no-store"
        response["X-Content-Type-Options"] = "nosniff"

        return response
    

class FinalAgreementListCreateView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        queryset = FinalAgreement.objects.filter(
            Q(service_request__customer=request.user)
            | Q(specialist=request.user)
        ).select_related(
            "service_request",
            "specialist",
        )

        serializer = FinalAgreementReadSerializer(
            queryset,
            many=True,
        )
        return Response(serializer.data)

    def post(self, request):
        serializer = FinalAgreementCreateSerializer(
            data=request.data,
            context={"request": request},
        )
        serializer.is_valid(raise_exception=True)
        agreement = serializer.save()

        return Response(
            FinalAgreementReadSerializer(agreement).data,
            status=status.HTTP_201_CREATED,
        )


class FinalAgreementResponseView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, agreement_id):
        agreement = FinalAgreement.objects.filter(
            pk=agreement_id,
            specialist=request.user,
        ).first()

        if agreement is None:
            raise NotFound("Final agreement not found.")

        serializer = FinalAgreementResponseSerializer(
            data=request.data,
            context={
                "request": request,
                "agreement_id": agreement_id,
            },
        )
        serializer.is_valid(raise_exception=True)
        agreement = serializer.save()

        return Response(
            FinalAgreementReadSerializer(agreement).data,
            status=status.HTTP_200_OK,
        )


class CompleteServiceRequestView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, request_id):
        try:
            service_request = complete_service_request(
                customer=request.user,
                service_request_id=request_id,
            )
        except DjangoValidationError as exc:
            raise ValidationError(exc.messages)

        return Response({
            "id": str(service_request.id),
            "status": service_request.status,
            "message": "درخواست با موفقیت تکمیل شد.",
        })


class CancelServiceRequestView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, request_id):
        reason = request.data.get("reason", "")

        if not isinstance(reason, str):
            raise ValidationError({
                "reason": "دلیل لغو باید متن باشد."
            })

        try:
            service_request = cancel_service_request(
                customer=request.user,
                service_request_id=request_id,
                reason=reason,
            )
        except DjangoValidationError as exc:
            raise ValidationError(exc.messages)

        return Response({
            "id": str(service_request.id),
            "status": service_request.status,
            "message": "درخواست با موفقیت لغو شد.",
        })

class GrantSpecialistPermissionView(APIView):
    permission_classes = [IsAuthenticated]

    def post(self, request, request_id):
        specialist_id = serializers.UUIDField().run_validation(
            request.data.get("specialist_id"),
        )

        try:
            permission, created = grant_specialist_permission(
                customer=request.user,
                service_request_id=request_id,
                specialist_id=specialist_id,
            )
        except DjangoValidationError as exc:
            raise ValidationError(exc.messages)

        return Response(
            {
                "id": str(permission.id),
                "specialist_id": str(permission.specialist_id),
                "created": created,
            },
            status=(
                status.HTTP_201_CREATED
                if created
                else status.HTTP_200_OK
            ),
        )