"""Serializers shared by the whole API (documentation of the common shapes)."""

from drf_spectacular.utils import inline_serializer
from rest_framework import serializers

# Standard error body. Built inline because a serializer class cannot declare a field
# named ``errors`` (it would shadow ``Serializer.errors``).
ErrorSerializer = inline_serializer(
    name="Error",
    fields={
        "type": serializers.CharField(help_text="validation_error, not_found, conflict…"),
        "detail": serializers.CharField(help_text="Message en français."),
        "errors": serializers.DictField(
            child=serializers.JSONField(), help_text="Messages par champ ; {} sinon."
        ),
    },
)


class HealthSerializer(serializers.Serializer):
    status = serializers.CharField(help_text="« ok » quand tout répond.")
    database = serializers.CharField(help_text="« ok » quand PostgreSQL répond.")
    redis = serializers.CharField(help_text="« ok » quand Redis répond.")
