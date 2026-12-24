
from django.conf import settings
from django.contrib.auth import login
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect

from rest_framework import status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.services.authentication import authenticate_eitaa_user
from apps.accounts.services.eitaa_auth import InvalidInitData

from .serializers import EitaaAuthenticationSerializer
from django.http import JsonResponse
from django.views.decorators.csrf import ensure_csrf_cookie


@method_decorator(csrf_protect, name="dispatch")
class EitaaAuthenticationView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        serializer = EitaaAuthenticationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        bot_token = settings.EITAA_BOT_TOKEN

        if not bot_token:
            return Response(
                {"detail": "Authentication service is not configured."},
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        try:
            user = authenticate_eitaa_user(
                init_data=serializer.validated_data["init_data"],
                bot_token=bot_token,
            )
        except InvalidInitData:
            return Response(
                {"detail": "Invalid authentication data."},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        if not user.is_active:
            return Response(
                {"detail": "This account is inactive."},
                status=status.HTTP_403_FORBIDDEN,
            )

        login(
            request._request,
            user,
            backend="django.contrib.auth.backends.ModelBackend",
        )

        return Response(
            {
                "detail": "Authentication successful.",
                "user": {
                    "id": str(user.id),
                    "first_name": user.first_name,
                    "last_name": user.last_name,
                },
            },
            status=status.HTTP_200_OK,
        )

@ensure_csrf_cookie
def csrf_token_view(request):
    return JsonResponse({"detail": "CSRF cookie set."})


class CurrentUserView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        user = request.user

        return Response({
            "id": str(user.id),
            "first_name": user.first_name,
            "last_name": user.last_name,
            "roles": list(
                user.roles.order_by("role").values_list(
                    "role",
                    flat=True,
                )
            ),
        })
