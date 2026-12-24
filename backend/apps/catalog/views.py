from django.db.models import Prefetch
from django.shortcuts import get_object_or_404

from rest_framework.generics import ListAPIView
from rest_framework.permissions import AllowAny

from apps.catalog.models import (
    Category,
    Service,
    Specialty,
)
from apps.catalog.serializers import (
    CategoryReadSerializer,
    ServiceReadSerializer,
    SpecialtyReadSerializer,
)


class CategoryListView(ListAPIView):
    serializer_class = CategoryReadSerializer
    permission_classes = [AllowAny]

    def get_queryset(self):
        active_specialties = Specialty.objects.filter(
            is_active=True,
        )

        active_services = (
            Service.objects.filter(is_active=True)
            .prefetch_related(
                Prefetch(
                    "specialties",
                    queryset=active_specialties,
                )
            )
        )

        return (
            Category.objects.filter(is_active=True)
            .prefetch_related(
                Prefetch(
                    "services",
                    queryset=active_services,
                )
            )
        )


class CategoryServiceListView(ListAPIView):
    serializer_class = ServiceReadSerializer
    permission_classes = [AllowAny]

    def get_queryset(self):
        category = get_object_or_404(
            Category,
            pk=self.kwargs["category_id"],
            is_active=True,
        )

        return (
            Service.objects.filter(
                category=category,
                is_active=True,
            )
            .prefetch_related(
                Prefetch(
                    "specialties",
                    queryset=Specialty.objects.filter(
                        is_active=True,
                    ),
                )
            )
        )


class ServiceSpecialtyListView(ListAPIView):
    serializer_class = SpecialtyReadSerializer
    permission_classes = [AllowAny]

    def get_queryset(self):
        service = get_object_or_404(
            Service.objects.select_related("category"),
            pk=self.kwargs["service_id"],
            is_active=True,
            category__is_active=True,
        )

        return Specialty.objects.filter(
            services=service,
            is_active=True,
        )