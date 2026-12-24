from django.shortcuts import get_object_or_404

from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework import status

from apps.accounts.models import UserRole
from apps.profiles.models import SpecialistProfile
from apps.profiles.api.serializers import (
    SpecialistProfileReadSerializer,
    SpecialistProfileWriteSerializer,
)


class SpecialistProfileView(APIView):
    permission_classes = [IsAuthenticated]

    def check_specialist_role(self, user):
        return user.roles.filter(
            role=UserRole.Role.SPECIALIST
        ).exists()

    def get_profile(self, user):
        return get_object_or_404(
            SpecialistProfile.objects.prefetch_related(
                "specialties__specialty",
                "service_areas",
            ),
            user=user,
        )

    def get(self, request):
        if not self.check_specialist_role(request.user):
            return Response(
                {"detail": "Specialist role is required."},
                status=status.HTTP_403_FORBIDDEN,
            )

        profile = self.get_profile(request.user)

        serializer = SpecialistProfileReadSerializer(profile)

        return Response(serializer.data)

    def put(self, request):
        if not self.check_specialist_role(request.user):
            return Response(
                {"detail": "Specialist role is required."},
                status=status.HTTP_403_FORBIDDEN,
            )

        profile = SpecialistProfile.objects.filter(
            user=request.user
        ).first()

        is_create = profile is None

        serializer = SpecialistProfileWriteSerializer(
            instance=profile,
            data=request.data,
            partial=not is_create,
            context={"request": request},
        )
        serializer.is_valid(raise_exception=True)
        profile = serializer.save()

        response_serializer = SpecialistProfileReadSerializer(profile)

        return Response(
            response_serializer.data,
            status=(
                status.HTTP_201_CREATED
                if is_create
                else status.HTTP_200_OK
            ),
        )