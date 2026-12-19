"""Request validation and response shapes (DRF serializers)."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from django.conf import settings
from django.core.validators import RegexValidator
from rest_framework import serializers

from network.models import Edge, Node, RouteHistory

NAME_PATTERN = r"^[A-Za-z0-9._-]+$"
MAX_NAME_LENGTH = 64
MAX_LATENCY = Decimal("1000000")
MIN_LATENCY = Decimal("0.001")


class StrictCharField(serializers.CharField):
    """CharField that rejects non-string JSON values instead of coercing them (123 -> "123")."""

    def to_internal_value(self, data: Any) -> str:
        if not isinstance(data, str):
            self.fail("invalid")
        return super().to_internal_value(data)


# ----------------------------------------------------------------------- requests
class NodeCreateSerializer(serializers.Serializer[Any]):
    name = StrictCharField(
        max_length=MAX_NAME_LENGTH,
        validators=[
            RegexValidator(
                NAME_PATTERN, message="Name may only contain letters, digits, '.', '_' and '-'."
            )
        ],
    )


class EdgeCreateSerializer(serializers.Serializer[Any]):
    source = StrictCharField(max_length=MAX_NAME_LENGTH)  # type: ignore[assignment]  # DRF Field.source clash
    destination = StrictCharField(max_length=MAX_NAME_LENGTH)
    latency = serializers.DecimalField(
        max_digits=12,
        decimal_places=3,
        min_value=MIN_LATENCY,
        max_value=MAX_LATENCY,
        coerce_to_string=False,
    )


class RouteRequestSerializer(serializers.Serializer[Any]):
    source = StrictCharField(max_length=MAX_NAME_LENGTH)  # type: ignore[assignment]  # DRF Field.source clash
    destination = StrictCharField(max_length=MAX_NAME_LENGTH)


class PaginationQuerySerializer(serializers.Serializer[Any]):
    limit = serializers.IntegerField(
        required=False,
        min_value=1,
        max_value=settings.PAGINATION_MAX_LIMIT,
        default=settings.PAGINATION_DEFAULT_LIMIT,
    )
    offset = serializers.IntegerField(required=False, min_value=0, default=0)


class HistoryQuerySerializer(PaginationQuerySerializer):
    source = serializers.CharField(required=False, max_length=MAX_NAME_LENGTH)  # type: ignore[assignment]  # DRF Field.source clash
    destination = serializers.CharField(required=False, max_length=MAX_NAME_LENGTH)
    date_from = serializers.DateTimeField(required=False)
    date_to = serializers.DateTimeField(required=False)

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        date_from, date_to = attrs.get("date_from"), attrs.get("date_to")
        if date_from and date_to and date_from > date_to:
            raise serializers.ValidationError("date_from must not be later than date_to.")
        return attrs


# ---------------------------------------------------------------------- responses
class NodeSerializer(serializers.ModelSerializer[Node]):
    class Meta:
        model = Node
        fields = ["id", "name"]


class EdgeSerializer(serializers.ModelSerializer[Edge]):
    source = serializers.CharField(source="source.name")  # type: ignore[assignment]  # DRF Field.source clash
    destination = serializers.CharField(source="destination.name")
    latency = serializers.DecimalField(max_digits=12, decimal_places=3, coerce_to_string=False)

    class Meta:
        model = Edge
        fields = ["id", "source", "destination", "latency"]


class RouteResponseSerializer(serializers.Serializer[Any]):
    total_latency = serializers.DecimalField(
        max_digits=14, decimal_places=3, coerce_to_string=False
    )
    path = serializers.ListField(child=serializers.CharField())


class RouteHistorySerializer(serializers.ModelSerializer[RouteHistory]):
    source = serializers.CharField(source="source_name")  # type: ignore[assignment]  # DRF Field.source clash
    destination = serializers.CharField(source="destination_name")
    total_latency = serializers.DecimalField(
        max_digits=14, decimal_places=3, coerce_to_string=False, allow_null=True
    )

    class Meta:
        model = RouteHistory
        fields = ["id", "source", "destination", "status", "total_latency", "path", "created_at"]


class ErrorDetailSerializer(serializers.Serializer[Any]):
    code = serializers.CharField()
    message = serializers.CharField()
    details = serializers.JSONField(required=False)


class ErrorResponseSerializer(serializers.Serializer[Any]):
    success = serializers.BooleanField(default=False)
    error = ErrorDetailSerializer()
