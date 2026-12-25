"""Serializers of analytics runs and ABC/XYZ classifications (``endpoints.md`` § 11)."""

from __future__ import annotations

from typing import Any

from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.analytics.models import (
    AnalyticsRun,
    DemandProfile,
    Forecast,
    ProductClassification,
    RunModule,
    TrendDirection,
)
from apps.analytics.selectors import accuracy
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
    horizon_weeks = serializers.IntegerField(
        min_value=1,
        max_value=12,
        required=False,
        help_text="Horizon des prévisions, en semaines (1 à 12).",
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


# ─── Forecasts (§ 11.2) ───────────────────────────────────────────────


def _qty(**kwargs: Any) -> serializers.DecimalField:
    return serializers.DecimalField(max_digits=14, decimal_places=2, **kwargs)


def _ratio(**kwargs: Any) -> serializers.DecimalField:
    return serializers.DecimalField(max_digits=10, decimal_places=4, **kwargs)


class ForecastProductSerializer(serializers.ModelSerializer):
    category = serializers.CharField(source="category.name", read_only=True)

    class Meta:
        model = Product
        fields = ["id", "reference", "name", "category", "unit_price", "quantity"]
        read_only_fields = fields


class ForecastSerializer(serializers.ModelSerializer):
    run_id = serializers.IntegerField(read_only=True)
    product = ForecastProductSerializer(read_only=True)

    class Meta:
        model = Forecast
        fields = [
            "id",
            "run_id",
            "product",
            "model_name",
            "model_params",
            "period_start",
            "horizon",
            "predicted_qty",
            "lower",
            "upper",
            "actual_qty",
            "metrics",
            "is_low_confidence",
            "explanation",
        ]
        read_only_fields = fields


class ForecastOverviewItemSerializer(serializers.Serializer):
    """One product of /previsions (``ForecastOverviewItem``)."""

    product = ForecastProductSerializer(read_only=True)
    model_name = serializers.CharField()
    model_label = serializers.SerializerMethodField()
    wape = serializers.SerializerMethodField()
    accuracy = serializers.SerializerMethodField()
    mae = serializers.SerializerMethodField()
    bias = serializers.SerializerMethodField()
    beats_naive = serializers.SerializerMethodField()
    is_low_confidence = serializers.BooleanField()
    expected_qty = serializers.SerializerMethodField()
    expected_lower = serializers.SerializerMethodField()
    expected_upper = serializers.SerializerMethodField()
    last_period_actual_qty = serializers.SerializerMethodField()
    realized_wape = serializers.SerializerMethodField()
    realized_accuracy = serializers.SerializerMethodField()
    realized_weeks = serializers.SerializerMethodField()
    trend_direction = serializers.SerializerMethodField()
    trend_label = serializers.SerializerMethodField()
    abc_class = serializers.SerializerMethodField()
    xyz_class = serializers.SerializerMethodField()
    demand_profile = serializers.SerializerMethodField()
    demand_profile_display = serializers.SerializerMethodField()
    history_weeks = serializers.SerializerMethodField()
    explanation = serializers.CharField()

    def _metric(self, obj: Forecast, key: str) -> Any:
        return obj.metrics.get(key)

    def _decimal(self, value: Any, places: int) -> str | None:
        return None if value is None else f"{float(value):.{places}f}"

    def get_model_label(self, obj: Forecast) -> str:
        return self._metric(obj, "label") or obj.model_name

    @extend_schema_field(serializers.CharField(allow_null=True))
    def get_wape(self, obj: Forecast) -> str | None:
        return self._decimal(self._metric(obj, "wape"), 4)

    @extend_schema_field(serializers.CharField(allow_null=True))
    def get_accuracy(self, obj: Forecast) -> str | None:
        return self._decimal(accuracy(self._metric(obj, "wape")), 4)

    @extend_schema_field(serializers.CharField(allow_null=True))
    def get_mae(self, obj: Forecast) -> str | None:
        return self._decimal(self._metric(obj, "mae"), 2)

    @extend_schema_field(serializers.CharField(allow_null=True))
    def get_bias(self, obj: Forecast) -> str | None:
        return self._decimal(self._metric(obj, "bias"), 2)

    def get_beats_naive(self, obj: Forecast) -> bool:
        return bool(self._metric(obj, "beats_naive"))

    def _total(self, obj: Forecast, key: str) -> str | None:
        return self._decimal((self._metric(obj, "total") or {}).get(key), 2)

    @extend_schema_field(serializers.CharField(allow_null=True))
    def get_expected_qty(self, obj: Forecast) -> str | None:
        return self._total(obj, "predicted_qty")

    @extend_schema_field(serializers.CharField(allow_null=True))
    def get_expected_lower(self, obj: Forecast) -> str | None:
        return self._total(obj, "lower")

    @extend_schema_field(serializers.CharField(allow_null=True))
    def get_expected_upper(self, obj: Forecast) -> str | None:
        return self._total(obj, "upper")

    @extend_schema_field(serializers.IntegerField(allow_null=True))
    def get_last_period_actual_qty(self, obj: Forecast) -> int | None:
        return self._metric(obj, "last_week_qty")

    def _realized(self, obj: Forecast) -> dict[str, Any]:
        return self.context.get("realized", {}).get(obj.product_id, {})  # pyright: ignore[reportAttributeAccessIssue]

    @extend_schema_field(serializers.CharField(allow_null=True))
    def get_realized_wape(self, obj: Forecast) -> str | None:
        return self._decimal(self._realized(obj).get("wape"), 4)

    @extend_schema_field(serializers.CharField(allow_null=True))
    def get_realized_accuracy(self, obj: Forecast) -> str | None:
        return self._decimal(self._realized(obj).get("accuracy"), 4)

    def get_realized_weeks(self, obj: Forecast) -> int:
        return int(self._realized(obj).get("weeks", 0))

    @extend_schema_field(serializers.ChoiceField(choices=TrendDirection.choices, allow_null=True))
    def get_trend_direction(self, obj: Forecast) -> str | None:
        return obj.trend.get("direction")

    def get_trend_label(self, obj: Forecast) -> str:
        return obj.trend.get("label", "")

    @extend_schema_field(serializers.CharField(allow_null=True))
    def get_abc_class(self, obj: Forecast) -> str | None:
        return self._metric(obj, "abc_class")

    @extend_schema_field(serializers.CharField(allow_null=True))
    def get_xyz_class(self, obj: Forecast) -> str | None:
        return self._metric(obj, "xyz_class")

    @extend_schema_field(serializers.ChoiceField(choices=DemandProfile.choices))
    def get_demand_profile(self, obj: Forecast) -> str:
        return self._metric(obj, "demand_profile") or DemandProfile.NO_DEMAND

    def get_demand_profile_display(self, obj: Forecast) -> str:
        return str(DemandProfile(self.get_demand_profile(obj)).label)

    def get_history_weeks(self, obj: Forecast) -> int:
        return int(self._metric(obj, "history_weeks") or 0)


class ModelWinSerializer(serializers.Serializer):
    model_name = serializers.CharField()
    label = serializers.CharField()  # pyright: ignore[reportAssignmentType]
    count = serializers.IntegerField()


class RealizedAccuracySerializer(serializers.Serializer):
    wape = _ratio(allow_null=True)
    accuracy = _ratio(allow_null=True)
    weeks = serializers.IntegerField()


class ForecastSummarySerializer(serializers.Serializer):
    run_id = serializers.IntegerField(allow_null=True)
    finished_at = serializers.DateTimeField(allow_null=True)
    duration_seconds = serializers.FloatField(allow_null=True)
    products = serializers.IntegerField()
    horizon_weeks = serializers.IntegerField(allow_null=True)
    period_start = serializers.DateField(allow_null=True)
    period_end = serializers.DateField(allow_null=True)
    evaluated = serializers.IntegerField()
    beats_naive = serializers.IntegerField()
    beats_naive_share = _ratio(allow_null=True)
    wape = _ratio(allow_null=True)
    naive_wape = _ratio(allow_null=True)
    accuracy = _ratio(allow_null=True)
    naive_accuracy = _ratio(allow_null=True)
    low_confidence = serializers.IntegerField()
    wins = ModelWinSerializer(many=True)
    realized = RealizedAccuracySerializer()
    peak_memory_mb = serializers.FloatField(allow_null=True)
    explanations = serializers.ListField(child=serializers.CharField())


class ForecastWeekSerializer(serializers.ModelSerializer):
    class Meta:
        model = Forecast
        fields = ["period_start", "horizon", "predicted_qty", "lower", "upper"]
        read_only_fields = fields


class PastForecastSerializer(serializers.ModelSerializer):
    run_id = serializers.IntegerField(read_only=True)

    class Meta:
        model = Forecast
        fields = ["period_start", "run_id", "predicted_qty", "lower", "upper", "actual_qty"]
        read_only_fields = fields


class HistoryWeekSerializer(serializers.Serializer):
    period_start = serializers.DateField()
    actual_qty = serializers.IntegerField()


class FeatureImportanceSerializer(serializers.Serializer):
    feature = serializers.CharField()
    label = serializers.SerializerMethodField()  # pyright: ignore[reportAssignmentType]
    share = _ratio()

    def get_label(self, obj: dict[str, Any]) -> str:
        return feature_label(obj["feature"])


class ChosenModelSerializer(serializers.Serializer):
    name = serializers.CharField()
    label = serializers.CharField()  # pyright: ignore[reportAssignmentType]
    params = serializers.DictField()
    reason = serializers.CharField()
    is_low_confidence = serializers.BooleanField()
    feature_importances = FeatureImportanceSerializer(many=True)


class ForecastMetricsSerializer(serializers.Serializer):
    mae = _qty(allow_null=True)
    rmse = _qty(allow_null=True)
    wape = _ratio(allow_null=True)
    bias = _qty(allow_null=True)
    accuracy = _ratio(allow_null=True)
    weeks = serializers.IntegerField()


class CandidateSerializer(serializers.Serializer):
    model_name = serializers.CharField()
    label = serializers.CharField()  # pyright: ignore[reportAssignmentType]
    mae = _qty()
    rmse = _qty()
    wape = _ratio(allow_null=True)
    bias = _qty()
    params = serializers.DictField()
    selected = serializers.BooleanField()


class TotalSerializer(serializers.Serializer):
    predicted_qty = _qty()
    lower = _qty()
    upper = _qty()


class TrendSerializer(serializers.Serializer):
    direction = serializers.ChoiceField(choices=TrendDirection.choices, allow_null=True)
    change_pct = _ratio(allow_null=True)
    label = serializers.CharField()  # pyright: ignore[reportAssignmentType]


class SeasonMonthSerializer(serializers.Serializer):
    month = serializers.IntegerField()
    avg_weekly_qty = _qty()
    index = serializers.DecimalField(max_digits=8, decimal_places=3, allow_null=True)


class SeasonalitySerializer(serializers.Serializer):
    by_month = SeasonMonthSerializer(many=True)
    peak_months = serializers.ListField(child=serializers.IntegerField())
    label = serializers.CharField()  # pyright: ignore[reportAssignmentType]


class ProductForecastSerializer(serializers.Serializer):
    product = ForecastProductSerializer()
    run_id = serializers.IntegerField()
    run_finished_at = serializers.DateTimeField(allow_null=True)
    history = HistoryWeekSerializer(many=True)
    forecast = ForecastWeekSerializer(many=True)
    past_forecasts = PastForecastSerializer(many=True)
    model = ChosenModelSerializer()
    metrics = ForecastMetricsSerializer()
    naive_metrics = ForecastMetricsSerializer(allow_null=True)
    candidates = CandidateSerializer(many=True)
    total = TotalSerializer()
    demand_profile = serializers.ChoiceField(choices=DemandProfile.choices)
    demand_profile_display = serializers.SerializerMethodField()
    history_weeks = serializers.IntegerField()
    realized_accuracy = RealizedAccuracySerializer()
    trend = TrendSerializer()
    seasonality = SeasonalitySerializer()
    disclaimer = serializers.CharField()

    def get_demand_profile_display(self, obj: dict[str, Any]) -> str:
        return str(DemandProfile(obj["demand_profile"]).label)


FEATURE_LABELS = {
    "trend": "Tendance (rang de la semaine)",
    "unit_price": "Prix unitaire",
    "week_sin": "Semaine de l'année",
    "week_cos": "Semaine de l'année",
    "month_sin": "Mois",
    "month_cos": "Mois",
    "category": "Catégorie",
    "abc_class": "Classe ABC",
    "xyz_class": "Classe XYZ",
    "demand_profile": "Profil de demande",
}


def feature_label(name: str) -> str:
    """« lag_1 » → « Demande il y a 1 semaine », « rolling_mean_4 » → « Moyenne des 4
    dernières semaines »…"""
    if name in FEATURE_LABELS:
        return FEATURE_LABELS[name]
    kind, _, number = name.rpartition("_")
    weeks = f"{number}\u00a0semaine{'' if number == '1' else 's'}"
    labels = {
        "lag": f"Demande il y a {weeks}",
        "rolling_mean": f"Moyenne des {weeks} précédentes",
        "rolling_std": f"Écart type des {weeks} précédentes",
        "rolling_min": f"Minimum des {weeks} précédentes",
        "rolling_max": f"Maximum des {weeks} précédentes",
    }
    return labels.get(kind, name)
