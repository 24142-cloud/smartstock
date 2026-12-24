"""Serializers shared by the whole API (documentation of the common shapes)."""

from decimal import Decimal
from typing import Any

from drf_spectacular.utils import extend_schema_field, inline_serializer
from rest_framework import serializers

from apps.core import audit
from apps.core.models import AuditLog, SystemSettings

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


class SystemSettingsSerializer(serializers.ModelSerializer):
    """Paramètres du système (toutes les colonnes du § 2.14 de l'ERD).

    Les règles croisées sont vérifiées sur les valeurs fusionnées : un PATCH qui n'envoie
    qu'un seuil est comparé à l'autre seuil enregistré.
    """

    updated_by = serializers.PrimaryKeyRelatedField(read_only=True)

    class Meta:
        model = SystemSettings
        exclude = ["id"]
        read_only_fields = ["updated_by", "updated_at"]
        extra_kwargs = {
            "ordering_cost": {"min_value": Decimal(0)},
            "purchase_budget": {"min_value": Decimal("0.01")},
        }

    def validate_working_days(self, value: list[int]) -> list[int]:
        if not value:
            raise serializers.ValidationError("Choisissez au moins un jour ouvré.")
        if any(day < 1 or day > 7 for day in value):
            raise serializers.ValidationError("Les jours vont de 1 (lundi) à 7 (dimanche).")
        return sorted(set(value))

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        stored = self.instance or SystemSettings()
        merged: dict[str, Any] = {name: attrs.get(name, getattr(stored, name)) for name in _CHECKED}
        errors: dict[str, str] = {}
        for low, high, message in _PAIRS:
            if merged[low] >= merged[high]:
                errors[low if low in attrs else high] = message
        for name, (lowest, highest) in _RANGES.items():
            if name in attrs and not (lowest < merged[name] <= highest):
                errors[name] = f"Valeur attendue entre {lowest} (exclu) et {highest}."
        total: Decimal = sum((merged[name] for name in _WEIGHTS), Decimal(0))
        if total != 1:
            name = next((n for n in _WEIGHTS if n in attrs), _WEIGHTS[0])
            errors[name] = "La somme des trois poids doit être égale à 1."
        if errors:
            raise serializers.ValidationError(errors)
        return attrs


_PAIRS: list[tuple[str, str, str]] = [
    ("abc_threshold_a", "abc_threshold_b", "Le seuil A doit être inférieur au seuil B."),
    ("xyz_threshold_x", "xyz_threshold_y", "Le seuil X doit être inférieur au seuil Y."),
    (
        "working_hours_start",
        "working_hours_end",
        "Le début des heures ouvrées doit précéder la fin.",
    ),
    (
        "anomaly_medium_threshold",
        "anomaly_high_threshold",
        "Le seuil de risque moyen doit être inférieur au seuil élevé.",
    ),
]
# Open-closed ranges ``lowest < value <= highest``.
_RANGES: dict[str, tuple[Decimal, Decimal]] = {
    "abc_threshold_a": (Decimal(0), Decimal("0.999")),
    "abc_threshold_b": (Decimal(0), Decimal("0.999")),
    "xyz_threshold_x": (Decimal(0), Decimal("99.99")),
    "service_level_a": (Decimal("0.499"), Decimal("0.999")),
    "service_level_b": (Decimal("0.499"), Decimal("0.999")),
    "service_level_c": (Decimal("0.499"), Decimal("0.999")),
    "holding_cost_rate": (Decimal(0), Decimal(1)),
    "anomaly_zscore_threshold": (Decimal(0), Decimal("99.99")),
    "anomaly_medium_threshold": (Decimal(0), Decimal(1)),
    "anomaly_high_threshold": (Decimal(0), Decimal(1)),
    "iforest_contamination": (Decimal(0), Decimal("0.5")),
}
_WEIGHTS = ["ensemble_weight_rules", "ensemble_weight_iforest", "ensemble_weight_lof"]
_CHECKED = {name for pair in _PAIRS for name in pair[:2]} | set(_RANGES) | set(_WEIGHTS)


class PublicSettingsSerializer(serializers.Serializer):
    company_name = serializers.CharField()
    currency = serializers.CharField()
    timezone = serializers.CharField()
    forecast_horizon_weeks = serializers.IntegerField()
    working_days = serializers.ListField(child=serializers.IntegerField())
    working_hours_start = serializers.TimeField()
    working_hours_end = serializers.TimeField()


class AuditActorSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    full_name = serializers.CharField(source="get_full_name")


class AuditLogSerializer(serializers.ModelSerializer):
    """``AuditLog`` (``endpoints.md`` § 13)."""

    actor = AuditActorSerializer(allow_null=True, read_only=True)
    action_display = serializers.CharField(source="get_action_display", read_only=True)
    target_type_display = serializers.SerializerMethodField()

    class Meta:
        model = AuditLog
        fields = [
            "id",
            "actor",
            "action",
            "action_display",
            "target_type",
            "target_type_display",
            "target_id",
            "target_repr",
            "changes",
            "ip",
            "created_at",
        ]
        read_only_fields = fields

    def get_target_type_display(self, entry: AuditLog) -> str:
        return audit.target_type_label(entry.target_type)


class AuditChangeSerializer(serializers.Serializer):
    field = serializers.CharField()
    label = serializers.CharField()  # pyright: ignore[reportAssignmentType]
    before = serializers.CharField(
        allow_null=True, help_text="Valeur avant ; `null` quand l'entrée enregistre une valeur."
    )
    after = serializers.CharField(help_text="Valeur après, ou valeur enregistrée.")


class AuditLogDetailSerializer(AuditLogSerializer):
    """With ``change_rows``: ``changes`` in French, ready to show (names, labels, dates)."""

    change_rows = serializers.SerializerMethodField()

    class Meta(AuditLogSerializer.Meta):
        fields = [*AuditLogSerializer.Meta.fields, "change_rows"]
        read_only_fields = fields

    @extend_schema_field(AuditChangeSerializer(many=True))
    def get_change_rows(self, entry: AuditLog) -> list[audit.ChangeRow]:
        return audit.change_rows(entry)
