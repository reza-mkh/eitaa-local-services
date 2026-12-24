from rest_framework import serializers


class EitaaAuthenticationSerializer(serializers.Serializer):
    init_data = serializers.CharField(
        required=True,
        allow_blank=False,
        trim_whitespace=False,
    )