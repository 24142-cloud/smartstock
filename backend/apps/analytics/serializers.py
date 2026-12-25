"""Serializers of analytics runs, classifications, forecasts and recommendations
(``endpoints.md`` § 11)."""

from __future__ import annotations

from datetime import timedelta
from decimal import Decimal
from typing import Any

from django.utils import timezone
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.analytics.models import (
    AnalyticsRun,
    Anomaly,
    AnomalyStatus,
    DemandProfile,
    Forecast,
    ProductClassification,
    Recommendation,
    RunModule,
    TrendDirection,
)
from apps.analytics.selectors import accuracy
from apps.analytics.services.abc_xyz import ADVICE
from apps.analytics.services.runs import AVAILABLE_MODULES, explanations, summary_text
from apps.catalog.models import Product
from apps.inventory.models import StockMovement
from apps.inventory.serializers import (
    MAX_DELIVERY_DAYS,
    MovementSerializer,
    ProductRefSerializer,
    PurchaseOrderDetailSerializer,
    UserRefSerializer,
)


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
    simulation_months = serializers.IntegerField(
        min_value=1,
        max_value=18,
        required=False,
        help_text="Période rejouée par la simulation du réapprovisionnement, en mois (1 à 18).",
    )


class RunCreateSerializer(serializers.Serializer):
    module = serializers.ChoiceField(
        choices=[(module, RunModule(module).label) for module in AVAILABLE_MODULES],
        error_messages={"invalid_choice": "Module inconnu."},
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


# ─── Recommendations ──────────────────────────────────────────────────


class RecommendationSupplierSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    name = serializers.CharField()


class RecommendationProductSerializer(serializers.Serializer):
    """The product of a recommendation (read from the recommendation: its ABC class is
    the latest one, annotated by the selector)."""

    id = serializers.IntegerField(source="product.id")
    reference = serializers.CharField(source="product.reference")
    name = serializers.CharField(source="product.name")
    category = serializers.CharField(source="product.category.name")
    abc_class = serializers.CharField(allow_null=True)
    unit_price = serializers.DecimalField(
        source="product.unit_price", max_digits=12, decimal_places=2
    )
    quantity = serializers.IntegerField(source="product.quantity")
    min_threshold = serializers.IntegerField(source="product.min_threshold")
    is_active = serializers.BooleanField(source="product.is_active")
    supplier = RecommendationSupplierSerializer(source="product.supplier")


class SimulationPolicySerializer(serializers.Serializer):
    trigger = serializers.IntegerField(
        help_text="Point de commande (recommandée, le dernier calculé) ou seuil minimal."
    )
    order_qty = serializers.IntegerField(help_text="Quantité commandée à chaque fois.")
    stockout_days = serializers.IntegerField()
    fill_rate = serializers.DecimalField(max_digits=4, decimal_places=3)
    demand = serializers.IntegerField()
    served = serializers.IntegerField()
    orders = serializers.IntegerField()
    avg_stock_value = serializers.DecimalField(max_digits=14, decimal_places=2)
    holding_cost = serializers.DecimalField(max_digits=14, decimal_places=2)
    ordering_cost = serializers.DecimalField(max_digits=14, decimal_places=2)
    total_cost = serializers.DecimalField(max_digits=14, decimal_places=2)


class SimulationDaySerializer(serializers.Serializer):
    date = serializers.DateField()
    recommended = serializers.IntegerField()
    current = serializers.IntegerField()


class SimulationSerializer(serializers.Serializer):
    months = serializers.IntegerField()
    start = serializers.DateField(allow_null=True)
    end = serializers.DateField(allow_null=True)
    lead_days = serializers.IntegerField()
    start_stock = serializers.IntegerField()
    lead_time_source = serializers.ChoiceField(
        choices=[("HISTORY", "Mesuré"), ("DECLARED", "Déclaré")]
    )
    z = serializers.DecimalField(max_digits=4, decimal_places=2)
    policy_abc_class = serializers.CharField(
        help_text="Classe ABC calculée sur les 12 mois précédant la période simulée (son z "
        "sert à la politique simulée)."
    )
    policy_z = serializers.DecimalField(max_digits=4, decimal_places=2)
    sentence = serializers.CharField()
    recommended = SimulationPolicySerializer()
    current = SimulationPolicySerializer()
    daily = SimulationDaySerializer(many=True)


class OrderLineRefSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    order_id = serializers.IntegerField()
    order_number = serializers.CharField()


class RecommendationSerializer(serializers.ModelSerializer):
    run_id = serializers.IntegerField(read_only=True)
    product = RecommendationProductSerializer(source="*", read_only=True)
    priority_display = serializers.CharField(source="get_priority_display", read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    decided_by = UserRefSerializer(read_only=True, allow_null=True)
    simulation = SimulationSerializer(read_only=True)
    purchase_order_line = serializers.SerializerMethodField()

    class Meta:
        model = Recommendation
        fields = [
            "id",
            "run_id",
            "product",
            "avg_daily_demand",
            "demand_std_daily",
            "lead_time_mean_days",
            "lead_time_std_days",
            "service_level",
            "on_hand",
            "pending_qty",
            "inventory_position",
            "days_of_cover",
            "safety_stock",
            "reorder_point",
            "eoq",
            "suggested_qty",
            "suggested_date",
            "priority",
            "priority_display",
            "estimated_cost",
            "within_budget",
            "budget_note",
            "rationale",
            "simulation",
            "status",
            "status_display",
            "decided_by",
            "decided_at",
            "dismiss_reason",
            "purchase_order_line",
            "created_at",
        ]
        read_only_fields = fields

    @extend_schema_field(OrderLineRefSerializer(allow_null=True))
    def get_purchase_order_line(self, recommendation: Recommendation) -> dict[str, Any] | None:
        line = getattr(recommendation, "purchase_order_line", None)
        if line is None:
            return None
        return {"id": line.pk, "order_id": line.order_id, "order_number": line.order.number}


class RecommendationItemSerializer(serializers.ModelSerializer):
    """A recommendation in the dashboard « À traiter » list."""

    product = RecommendationProductSerializer(source="*", read_only=True)
    priority_display = serializers.CharField(source="get_priority_display", read_only=True)

    class Meta:
        model = Recommendation
        fields = [
            "id",
            "product",
            "priority",
            "priority_display",
            "suggested_qty",
            "suggested_date",
            "estimated_cost",
            "days_of_cover",
            "lead_time_mean_days",
            "rationale",
        ]
        read_only_fields = fields


class RecommendationPrioritiesSerializer(serializers.Serializer):
    HIGH = serializers.IntegerField()
    MEDIUM = serializers.IntegerField()
    LOW = serializers.IntegerField()


class RecommendationBudgetSerializer(serializers.Serializer):
    amount = serializers.DecimalField(max_digits=14, decimal_places=2)
    used = serializers.DecimalField(
        max_digits=14,
        decimal_places=2,
        help_text="Coût des commandes retenues dans le budget (ignorées exclues).",
    )
    remaining = serializers.DecimalField(max_digits=14, decimal_places=2)
    excluded_count = serializers.IntegerField(
        help_text="Commandes à passer restées hors budget (encore à traiter)."
    )


class SimulationTotalsSerializer(serializers.Serializer):
    stockout_days = serializers.IntegerField()
    fill_rate = serializers.DecimalField(max_digits=4, decimal_places=3)
    avg_stock_value = serializers.DecimalField(max_digits=16, decimal_places=2)
    holding_cost = serializers.DecimalField(max_digits=16, decimal_places=2)
    ordering_cost = serializers.DecimalField(max_digits=16, decimal_places=2)
    total_cost = serializers.DecimalField(max_digits=16, decimal_places=2)
    orders = serializers.IntegerField()


class SimulationSummarySerializer(serializers.Serializer):
    products = serializers.IntegerField()
    months = serializers.IntegerField()
    fewer_stockouts = serializers.IntegerField(
        help_text="Produits avec moins de jours de rupture que le seuil actuel."
    )
    recommended = SimulationTotalsSerializer()
    current = SimulationTotalsSerializer()


class RecommendationSummarySerializer(serializers.Serializer):
    run_id = serializers.IntegerField(allow_null=True)
    generated_at = serializers.DateTimeField(allow_null=True)
    to_order_count = serializers.IntegerField(
        help_text="Recommandations à traiter dont la date suggérée est aujourd'hui ou passée."
    )
    open_count = serializers.IntegerField()
    high_priority_count = serializers.IntegerField()
    priorities = RecommendationPrioritiesSerializer(help_text="Recommandations à traiter.")
    total_estimated_cost = serializers.DecimalField(
        max_digits=16, decimal_places=2, help_text="Coût des commandes à passer aujourd'hui."
    )
    budget = RecommendationBudgetSerializer(allow_null=True)
    simulation = SimulationSummarySerializer(allow_null=True)
    explanations = serializers.ListField(child=serializers.CharField())


class CreateOrderItemSerializer(serializers.Serializer):
    recommendation = serializers.IntegerField(
        min_value=1, error_messages={"required": "Choisissez une recommandation."}
    )
    quantity = serializers.IntegerField(
        min_value=1,
        max_value=1_000_000,
        required=False,
        allow_null=True,
        help_text="Par défaut la quantité suggérée.",
        error_messages={
            "min_value": "La quantité doit être au moins 1.",
            "max_value": "La quantité ne peut pas dépasser 1 000 000.",
            "invalid": "Saisissez un nombre entier.",
        },
    )
    unit_cost = serializers.DecimalField(
        max_digits=12,
        decimal_places=2,
        min_value=Decimal("0"),
        required=False,
        allow_null=True,
        help_text="Par défaut le prix unitaire du produit.",
        error_messages={
            "min_value": "Le coût ne peut pas être négatif.",
            "invalid": "Saisissez un montant, par exemple 410 ou 410.50.",
            "max_decimal_places": "Deux décimales au plus.",
            "max_digits": "Montant trop grand.",
        },
    )


class CreateOrdersSerializer(serializers.Serializer):
    items = CreateOrderItemSerializer(
        many=True,
        max_length=100,  # pyright: ignore[reportCallIssue]
        error_messages={
            "required": "Sélectionnez au moins une recommandation.",
            "max_length": "100 recommandations au plus à la fois.",
        },
    )
    expected_at = serializers.DateField(
        required=False,
        allow_null=True,
        help_text="Par défaut aujourd'hui + délai effectif de chaque fournisseur.",
    )
    notes = serializers.CharField(required=False, allow_blank=True, max_length=2000)

    def validate_items(self, value: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if not value:
            raise serializers.ValidationError("Sélectionnez au moins une recommandation.")
        ids = [item["recommendation"] for item in value]
        if len(set(ids)) != len(ids):
            raise serializers.ValidationError("Une recommandation figure deux fois.")
        return value

    def validate_expected_at(self, value: Any) -> Any:
        if value is None:
            return value
        if value < timezone.localdate():
            raise serializers.ValidationError("La livraison prévue ne peut pas être passée.")
        if value > timezone.localdate() + timedelta(days=MAX_DELIVERY_DAYS):
            raise serializers.ValidationError(
                "La livraison prévue ne peut pas être à plus d'un an."
            )
        return value


class CreatedOrdersSerializer(serializers.Serializer):
    orders = PurchaseOrderDetailSerializer(many=True)


class DismissSerializer(serializers.Serializer):
    reason = serializers.CharField(
        max_length=500,
        error_messages={
            "required": "Indiquez pourquoi cette recommandation est ignorée.",
            "blank": "Indiquez pourquoi cette recommandation est ignorée.",
            "max_length": "500 caractères au plus.",
        },
    )


# ─── Anomalies ────────────────────────────────────────────────────────


class AnomalyMovementSerializer(serializers.ModelSerializer):
    class Meta:
        model = StockMovement
        fields = ["id", "movement_type", "reason", "quantity", "quantity_after", "occurred_at"]
        read_only_fields = fields


class ContributingFactorSerializer(serializers.Serializer):
    # ``source`` and ``label`` are the names of the API; DRF's metaclass moves declared
    # fields out of the class, so they do not shadow ``Field.source`` / ``Field.label``.
    source = serializers.ChoiceField(  # pyright: ignore[reportAssignmentType]
        choices=[
            ("rule", "Règle"),
            ("isolation_forest", "IsolationForest"),
            ("local_outlier_factor", "LocalOutlierFactor"),
        ]
    )
    name = serializers.CharField()
    label = serializers.CharField(help_text="Libellé français, prêt à afficher.")  # pyright: ignore[reportAssignmentType]
    value = serializers.JSONField(help_text="Nombre ou texte (« 22:14 »).")
    threshold = serializers.JSONField(required=False, allow_null=True)


class AnomalySerializer(serializers.ModelSerializer):
    run_id = serializers.IntegerField(read_only=True)
    product = ProductRefSerializer(read_only=True)
    movement = AnomalyMovementSerializer(read_only=True, allow_null=True)
    user = UserRefSerializer(read_only=True, allow_null=True)
    kind_display = serializers.CharField(source="get_kind_display", read_only=True)
    risk_level_display = serializers.CharField(source="get_risk_level_display", read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    contributing_factors = ContributingFactorSerializer(many=True, read_only=True)
    reviewed_by = UserRefSerializer(read_only=True, allow_null=True)

    class Meta:
        model = Anomaly
        fields = [
            "id",
            "run_id",
            "product",
            "movement",
            "user",
            "kind",
            "kind_display",
            "score",
            "risk_level",
            "risk_level_display",
            "explanation",
            "contributing_factors",
            "occurred_at",
            "detected_at",
            "status",
            "status_display",
            "review_comment",
            "reviewed_by",
            "reviewed_at",
        ]
        read_only_fields = fields


class AnomalyDetailSerializer(AnomalySerializer):
    related_movements = MovementSerializer(many=True, read_only=True)

    class Meta(AnomalySerializer.Meta):
        fields = [*AnomalySerializer.Meta.fields, "related_movements"]
        read_only_fields = fields


COMMENT_REQUIRED = {
    AnomalyStatus.JUSTIFIED: "Le commentaire est obligatoire pour une anomalie justifiée.",
    AnomalyStatus.FALSE_POSITIVE: "Le commentaire est obligatoire pour une fausse alerte.",
}


#: The verdicts of a review (``NEW`` is only the state before one).
REVIEW_STATUSES = [
    (AnomalyStatus.CONFIRMED, "Confirmée"),
    (AnomalyStatus.JUSTIFIED, "Justifiée"),
    (AnomalyStatus.FALSE_POSITIVE, "Fausse alerte"),
]


class ReviewSerializer(serializers.Serializer):
    status = serializers.ChoiceField(
        choices=REVIEW_STATUSES,
        error_messages={
            "invalid_choice": "Choisissez Confirmée, Justifiée ou Fausse alerte.",
            "required": "Choisissez le résultat de la vérification.",
        },
    )
    comment = serializers.CharField(
        max_length=1000,
        required=False,
        allow_blank=True,
        default="",
        trim_whitespace=True,
        error_messages={"max_length": "1 000 caractères au plus."},
    )

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        message = COMMENT_REQUIRED.get(attrs["status"])
        if message and not attrs.get("comment"):
            raise serializers.ValidationError({"comment": [message]})
        return attrs
