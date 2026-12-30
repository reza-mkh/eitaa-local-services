from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework.permissions import AllowAny
from apps.locations.models import (
    Country,
    Province,
    County,
    City,
    Neighborhood,
)
from apps.locations.serializers import (
    CountrySerializer,
    ProvinceSerializer,
    CountySerializer,
    CitySerializer,
    NeighborhoodSerializer,
)



class LocationListView(APIView):
    model = None
    serializer_class = None
    parent_parameter = None
    parent_filters = {}
    search_parameter = None
    search_limit = 50
    permission_classes = [AllowAny]

    def get(self, request):
        queryset = self.model.objects.filter(
            is_active=True,
            **self.parent_filters,
        )

        if self.parent_parameter:
            parent_id = request.query_params.get(
                self.parent_parameter
            )

            if not parent_id:
                return Response(
                    {
                        "detail": (
                            f"{self.parent_parameter} is required."
                        )
                    },
                    status=status.HTTP_400_BAD_REQUEST,
                )

            try:
                parent_id = serializers.UUIDField().run_validation(
                    parent_id
                )
            except serializers.ValidationError:
                return Response(
                    {"detail": "Invalid parent ID."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            queryset = queryset.filter(
                **{f"{self.parent_field}_id": parent_id}
            )

        if self.search_parameter:
            search_term = request.query_params.get(
                self.search_parameter,
                "",
            ).strip()

            if not search_term:
                return Response([])

            queryset = (
                queryset
                .filter(display_name__icontains=search_term)
                .order_by("display_name", "id")[:self.search_limit]
            )

        serializer = self.serializer_class(
            queryset,
            many=True,
        )

        return Response(serializer.data)

class CountryListView(LocationListView):
    model = Country
    serializer_class = CountrySerializer


class ProvinceListView(LocationListView):
    model = Province
    serializer_class = ProvinceSerializer
    parent_parameter = "country_id"
    parent_field = "country"
    parent_filters = {
        "country__is_active": True,
    }


class CountyListView(LocationListView):
    model = County
    serializer_class = CountySerializer
    parent_parameter = "province_id"
    parent_field = "province"
    parent_filters = {
        "province__is_active": True,
        "province__country__is_active": True,
    }


class CityListView(LocationListView):
    model = City
    serializer_class = CitySerializer
    parent_parameter = "county_id"
    parent_field = "county"
    search_parameter = "search"
    parent_filters = {
        "county__is_active": True,
        "county__province__is_active": True,
        "county__province__country__is_active": True,
    }


class NeighborhoodListView(LocationListView):
    model = Neighborhood
    serializer_class = NeighborhoodSerializer
    parent_parameter = "city_id"
    parent_field = "city"
    parent_filters = {
        "city__is_active": True,
        "city__county__is_active": True,
        "city__county__province__is_active": True,
        "city__county__province__country__is_active": True,
    }