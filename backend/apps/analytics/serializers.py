"""Serializers of analytics runs and ABC/XYZ classifications (``endpoints.md`` § 11)."""

from __future__ import annotations

from typing import Any

from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.analytics.models import AnalyticsRun, ProductClassification, RunModule
from apps.analytics.services.abc_xyz import ADVICE
from apps.analytics.services.runs import AVAILABLE_MODULES, explanations, summary_text
from apps.catalog.models import Product
from apps.inventory.serializers import UserRefSerializer


class RunTextMixin(serializers.Serializer):
    summary_text = serializers.SerializerMethodField(
        help_text="Résumé en français : résultat d'une exécution réussie, message d'échec, "
        "vide tant qu'elle est en attente ou en cours."
    )
    explanations = serializers.SerializerMethodField(
        help_text="Phrases d'explication des résultats (« Classe A : 14 produits… »)."
    )

    def get_summary_text(self, run: AnalyticsRun) -> str:
        return summary_text(run)

    def get_explanations(self, run: AnalyticsRun) -> list[str]:
        return explanations(run)


class RunStepSerializer(RunTextMixin, serializers.ModelSerializer):
    module_display = serializers.CharField(source="get_module_display", read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    duration_seconds = serializers.FloatField(read_only=True, allow_null=True)

    class Meta:
        model = AnalyticsRun
        fields = [
            "id",
            "module",
            "module_display",
            "status",
            "status_display",
            "started_at",
            "finished_at",
            "duration_seconds",
            "summary",
            "summary_text",
            "explanations",
            "error",
        ]
        read_only_fields = fields


class AnalyticsRunSerializer(RunTextMixin, serializers.ModelSerializer):
    module_display = serializers.CharField(source="get_module_display", read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    triggered_by = UserRefSerializer(read_only=True, allow_null=True)
    duration_seconds = serializers.FloatField(read_only=True, allow_null=True)
    steps = RunStepSerializer(many=True, read_only=True)

    class Meta:
        model = AnalyticsRun
        fields = [
            "id",
            "module",
            "module_display",
            "status",
            "status_display",
            "triggered_by",
            "created_at",
            "started_at",
            "finished_at",
            "duration_seconds",
            "parameters",
            "summary",
            "summary_text",
            "explanations",
            "error",
            "steps",
        ]
        read_only_fields = fields


class RunParametersSerializer(serializers.Serializer):
    """Overrides accepted for a run; the other values come from ``SystemSettings``."""

    classification_months = serializers.IntegerField(
        min_value=3,
        max_value=36,
        required=False,
        help_text="Période de la classification ABC/XYZ, en mois complets (3 à 36).",
    )


class RunCreateSerializer(serializers.Serializer):
    module = serializers.ChoiceField(
        choices=[(module, RunModule(module).label) for module in AVAILABLE_MODULES],
        error_messages={"invalid_choice": "Module inconnu ou pas encore disponible."},
    )
    parameters = RunParametersSerializer(required=False)


class ClassificationProductSerializer(serializers.ModelSerializer):
    category = serializers.CharField(source="category.name", read_only=True)

    class Meta:
        model = Product
        fields = ["id", "reference", "name", "category", "unit_price"]
        read_only_fields = fields


class ClassificationSerializer(serializers.ModelSerializer):
    run_id = serializers.IntegerField(read_only=True)
    product = ClassificationProductSerializer(read_only=True)
    cell = serializers.CharField(read_only=True)
    previous_cell = serializers.CharField(read_only=True, allow_null=True)
    demand_profile_display = serializers.CharField(
        source="get_demand_profile_display", read_only=True
    )
    class_changed = serializers.BooleanField(read_only=True)
    needs_attention = serializers.BooleanField(read_only=True)
    advice = serializers.SerializerMethodField()
    run_finished_at = serializers.DateTimeField(source="run.finished_at", read_only=True)

    class Meta:
        model = ProductClassification
        fields = [
            "id",
            "run_id",
            "run_finished_at",
            "product",
            "abc_class",
            "xyz_class",
            "cell",
            "demand_profile",
            "demand_profile_display",
            "demand_qty",
            "consumption_value",
            "value_share",
            "cumulative_share",
            "cv",
            "adi",
            "cv2",
            "previous_abc_class",
            "previous_xyz_class",
            "previous_cell",
            "class_changed",
            "needs_attention",
            "explanation",
            "advice",
            "period_start",
            "period_end",
        ]
        read_only_fields = fields

    def get_advice(self, obj: ProductClassification) -> str:
        return ADVICE[obj.cell]


class MatrixCellSerializer(serializers.Serializer):
    abc_class = serializers.CharField()
    xyz_class = serializers.CharField()
    product_count = serializers.IntegerField()
    consumption_value = serializers.DecimalField(max_digits=16, decimal_places=2)
    value_share = serializers.DecimalField(max_digits=7, decimal_places=6)
    needs_attention = serializers.BooleanField()
    advice = serializers.CharField()


class ClassificationMatrixSerializer(serializers.Serializer):
    run_id = serializers.IntegerField(allow_null=True)
    finished_at = serializers.DateTimeField(allow_null=True)
    period_start = serializers.DateField(allow_null=True)
    period_end = serializers.DateField(allow_null=True)
    total_value = serializers.DecimalField(max_digits=16, decimal_places=2)
    product_count = serializers.IntegerField()
    explanations = serializers.ListField(child=serializers.CharField())
    cells = MatrixCellSerializer(many=True)


class ParetoPointSerializer(serializers.Serializer):
    product = serializers.SerializerMethodField()
    consumption_value = serializers.DecimalField(max_digits=14, decimal_places=2)
    value_share = serializers.DecimalField(max_digits=7, decimal_places=6)
    cumulative_share = serializers.DecimalField(max_digits=7, decimal_places=6)
    abc_class = serializers.CharField()

    @extend_schema_field(
        {
            "type": "object",
            "properties": {
                "id": {"type": "integer"},
                "reference": {"type": "string"},
                "name": {"type": "string"},
            },
            "required": ["id", "reference", "name"],
        }
    )
    def get_product(self, obj: ProductClassification) -> dict[str, Any]:
        product = obj.product
        return {"id": product.pk, "reference": product.reference, "name": product.name}


class ParetoSerializer(serializers.Serializer):
    run_id = serializers.IntegerField(allow_null=True)
    total_value = serializers.DecimalField(max_digits=16, decimal_places=2)
    threshold_a = serializers.FloatField(allow_null=True)
    threshold_b = serializers.FloatField(allow_null=True)
    points = ParetoPointSerializer(many=True)
