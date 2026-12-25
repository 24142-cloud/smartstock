"""Models of the analytics app: analytics runs and their results.

Every result belongs to the ``AnalyticsRun`` that computed it, so a page can show when and
with which parameters it was obtained, and a failed or running computation never replaces
the results of the last successful one.
"""

from __future__ import annotations

from django.conf import settings
from django.db import models
from django.db.models import F, Q
from django.utils import timezone

from apps.catalog.models import Product


class RunModule(models.TextChoices):
    ABC_XYZ = "ABC_XYZ", "Classification ABC/XYZ"
    FORECAST = "FORECAST", "Prévisions"
    REPLENISHMENT = "REPLENISHMENT", "Réapprovisionnement"
    ANOMALIES = "ANOMALIES", "Détection d'anomalies"
    ALL = "ALL", "Toutes les analyses"


class RunStatus(models.TextChoices):
    QUEUED = "QUEUED", "En attente"
    RUNNING = "RUNNING", "En cours"
    SUCCESS = "SUCCESS", "Terminée"
    FAILED = "FAILED", "Échouée"


ACTIVE_STATUSES = (RunStatus.QUEUED, RunStatus.RUNNING)


class AnalyticsRun(models.Model):
    """One computation of a module, or an ``ALL`` chain whose steps are its children."""

    parent = models.ForeignKey(
        "self", on_delete=models.CASCADE, null=True, blank=True, related_name="steps"
    )
    module = models.CharField("module", max_length=15, choices=RunModule.choices)
    status = models.CharField(
        "statut", max_length=10, choices=RunStatus.choices, default=RunStatus.QUEUED
    )
    triggered_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="analytics_runs",
        help_text="Vide pour une exécution planifiée ou lancée en ligne de commande.",
    )
    celery_task_id = models.CharField(max_length=255, blank=True, default="")
    parameters = models.JSONField("paramètres", default=dict, blank=True)
    summary = models.JSONField("résumé", default=dict, blank=True)
    error = models.TextField("erreur", blank=True, default="")
    created_at = models.DateTimeField("mise en file", default=timezone.now)
    started_at = models.DateTimeField("début", null=True, blank=True)
    finished_at = models.DateTimeField("fin", null=True, blank=True)

    class Meta:
        verbose_name = "exécution d'analyse"
        verbose_name_plural = "exécutions d'analyse"
        constraints = [
            models.CheckConstraint(
                condition=Q(module__in=RunModule.values), name="run_module_valid"
            ),
            models.CheckConstraint(
                condition=Q(status__in=RunStatus.values), name="run_status_valid"
            ),
            models.CheckConstraint(
                condition=~Q(status__in=[RunStatus.SUCCESS, RunStatus.FAILED])
                | Q(finished_at__isnull=False),
                name="run_finished_consistent",
            ),
            models.UniqueConstraint(
                fields=["module"],
                condition=Q(status__in=ACTIVE_STATUSES),
                name="run_one_active_per_module",
            ),
        ]
        indexes = [
            models.Index(
                F("module"),
                F("status"),
                F("finished_at").desc(),
                name="run_module_status_finished_ix",
            )
        ]

    def __str__(self) -> str:
        return f"Exécution n° {self.pk} · {self.get_module_display()}"  # pyright: ignore[reportAttributeAccessIssue]

    @property
    def is_active(self) -> bool:
        return self.status in ACTIVE_STATUSES

    @property
    def duration_seconds(self) -> float | None:
        if self.started_at is None or self.finished_at is None:
            return None
        return round((self.finished_at - self.started_at).total_seconds(), 1)


class AbcClass(models.TextChoices):
    A = "A", "A"
    B = "B", "B"
    C = "C", "C"


class XyzClass(models.TextChoices):
    X = "X", "X"
    Y = "Y", "Y"
    Z = "Z", "Z"


class DemandProfile(models.TextChoices):
    SMOOTH = "SMOOTH", "Régulière"
    ERRATIC = "ERRATIC", "Erratique"
    INTERMITTENT = "INTERMITTENT", "Intermittente"
    LUMPY = "LUMPY", "Sporadique"
    NO_DEMAND = "NO_DEMAND", "Aucune demande"


#: Cells where value is high and demand hard to predict: watched closely.
ATTENTION_CELLS = ("AY", "AZ", "BZ")


class ProductClassification(models.Model):
    """The ABC (value) and XYZ (regularity) class of one product, for one run."""

    run = models.ForeignKey(AnalyticsRun, on_delete=models.CASCADE, related_name="classifications")
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="classifications")
    abc_class = models.CharField("classe ABC", max_length=1, choices=AbcClass.choices)
    xyz_class = models.CharField("classe XYZ", max_length=1, choices=XyzClass.choices)
    demand_profile = models.CharField(
        "profil de demande", max_length=15, choices=DemandProfile.choices
    )
    demand_qty = models.PositiveIntegerField("demande")
    consumption_value = models.DecimalField("valeur consommée", max_digits=14, decimal_places=2)
    value_share = models.DecimalField("part de la valeur", max_digits=7, decimal_places=6)
    cumulative_share = models.DecimalField("part cumulée", max_digits=7, decimal_places=6)
    cv = models.DecimalField("CV mensuel", max_digits=8, decimal_places=4, null=True, blank=True)
    adi = models.DecimalField("ADI", max_digits=8, decimal_places=4, null=True, blank=True)
    cv2 = models.DecimalField("CV²", max_digits=8, decimal_places=4, null=True, blank=True)
    # NULL = no previous run (the ERD keeps it distinct from a class).
    previous_abc_class = models.CharField(  # noqa: DJ001
        "classe ABC précédente", max_length=1, choices=AbcClass.choices, blank=True, null=True
    )
    previous_xyz_class = models.CharField(  # noqa: DJ001
        "classe XYZ précédente", max_length=1, choices=XyzClass.choices, blank=True, null=True
    )
    explanation = models.CharField("explication", max_length=400)
    period_start = models.DateField("début de la période")
    period_end = models.DateField("fin de la période")
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        verbose_name = "classification ABC/XYZ"
        verbose_name_plural = "classifications ABC/XYZ"
        constraints = [
            models.UniqueConstraint(
                fields=["run", "product"], name="classification_run_product_unique"
            ),
            models.CheckConstraint(
                condition=Q(abc_class__in=AbcClass.values), name="classification_abc_valid"
            ),
            models.CheckConstraint(
                condition=Q(xyz_class__in=XyzClass.values), name="classification_xyz_valid"
            ),
            models.CheckConstraint(
                condition=Q(demand_profile__in=DemandProfile.values),
                name="classification_profile_valid",
            ),
            models.CheckConstraint(
                condition=Q(consumption_value__gte=0), name="classification_value_gte_0"
            ),
            models.CheckConstraint(
                condition=Q(value_share__gte=0) & Q(value_share__lte=1),
                name="classification_share_range",
            ),
            models.CheckConstraint(
                condition=Q(cumulative_share__gte=0) & Q(cumulative_share__lte=1),
                name="classification_cumulative_range",
            ),
            models.CheckConstraint(
                condition=Q(period_start__lt=F("period_end")),
                name="classification_period_valid",
            ),
        ]
        indexes = [
            models.Index(fields=["abc_class", "xyz_class"], name="classification_cell_ix"),
            models.Index(fields=["product", "created_at"], name="classification_history_ix"),
        ]

    def __str__(self) -> str:
        return f"{self.product} · {self.cell}"

    @property
    def cell(self) -> str:
        return f"{self.abc_class}{self.xyz_class}"

    @property
    def previous_cell(self) -> str | None:
        if self.previous_abc_class is None or self.previous_xyz_class is None:
            return None
        return f"{self.previous_abc_class}{self.previous_xyz_class}"

    @property
    def class_changed(self) -> bool:
        return self.previous_cell is not None and self.previous_cell != self.cell

    @property
    def needs_attention(self) -> bool:
        return self.cell in ATTENTION_CELLS


class TrendDirection(models.TextChoices):
    UP = "UP", "En hausse"
    DOWN = "DOWN", "En baisse"
    STABLE = "STABLE", "Stable"


class Forecast(models.Model):
    """The demand forecast of one product for one week, by one run.

    Product-level results (chosen model, backtest metrics and the comparison of every
    candidate, trend, seasonality) are repeated on each week of the horizon, so one row
    is enough to describe the forecast.
    """

    run = models.ForeignKey(AnalyticsRun, on_delete=models.CASCADE, related_name="forecasts")
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="forecasts")
    model_name = models.CharField("modèle retenu", max_length=50)
    model_params = models.JSONField("hyperparamètres", default=dict, blank=True)
    period_start = models.DateField("semaine prévue (lundi)")
    horizon = models.PositiveSmallIntegerField("rang de la semaine")
    predicted_qty = models.DecimalField("demande estimée", max_digits=12, decimal_places=2)
    lower = models.DecimalField("borne basse (80 %)", max_digits=12, decimal_places=2)
    upper = models.DecimalField("borne haute (80 %)", max_digits=12, decimal_places=2)
    actual_qty = models.IntegerField("demande réelle", null=True, blank=True)
    metrics = models.JSONField("métriques", default=dict, blank=True)
    feature_importances = models.JSONField("importance des variables", null=True, blank=True)
    trend = models.JSONField("tendance", default=dict, blank=True)
    seasonality = models.JSONField("saisonnalité", default=dict, blank=True)
    is_low_confidence = models.BooleanField("confiance faible", default=False)
    explanation = models.TextField("explication", blank=True, default="")
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        verbose_name = "prévision"
        verbose_name_plural = "prévisions"
        constraints = [
            models.UniqueConstraint(
                fields=["run", "product", "period_start"],
                name="forecast_run_product_period_unique",
            ),
            models.CheckConstraint(
                condition=Q(horizon__gte=1) & Q(horizon__lte=12), name="forecast_horizon_range"
            ),
            models.CheckConstraint(
                condition=Q(lower__gte=0)
                & Q(lower__lte=F("predicted_qty"))
                & Q(predicted_qty__lte=F("upper")),
                name="forecast_interval_valid",
            ),
        ]
        indexes = [
            models.Index(fields=["product", "period_start"], name="forecast_product_period_ix"),
            models.Index(
                fields=["period_start"],
                condition=Q(actual_qty__isnull=True),
                name="forecast_pending_actual_ix",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.product} · semaine du {self.period_start:%d/%m/%Y}"


class Priority(models.TextChoices):
    HIGH = "HIGH", "Haute"
    MEDIUM = "MEDIUM", "Moyenne"
    LOW = "LOW", "Basse"


class RecommendationStatus(models.TextChoices):
    OPEN = "OPEN", "À traiter"
    ORDERED = "ORDERED", "Commandée"
    DISMISSED = "DISMISSED", "Ignorée"


class Recommendation(models.Model):
    """The replenishment advice for one product, by one run: the inputs used, the
    computed policy (safety stock, reorder point, EOQ), the suggested order and its
    simulation against the current threshold, and the user's decision."""

    run = models.ForeignKey(AnalyticsRun, on_delete=models.CASCADE, related_name="recommendations")
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="recommendations")
    avg_daily_demand = models.DecimalField(
        "demande moyenne journalière", max_digits=12, decimal_places=4
    )
    demand_std_daily = models.DecimalField("écart-type journalier", max_digits=12, decimal_places=4)
    lead_time_mean_days = models.DecimalField("délai moyen (jours)", max_digits=6, decimal_places=2)
    lead_time_std_days = models.DecimalField("écart-type du délai", max_digits=6, decimal_places=2)
    service_level = models.DecimalField("taux de service cible", max_digits=4, decimal_places=3)
    on_hand = models.PositiveIntegerField("stock physique")
    pending_qty = models.PositiveIntegerField("à recevoir")
    inventory_position = models.IntegerField("position de stock")
    days_of_cover = models.DecimalField(
        "couverture (jours)", max_digits=8, decimal_places=1, null=True, blank=True
    )
    safety_stock = models.PositiveIntegerField("stock de sécurité")
    reorder_point = models.PositiveIntegerField("point de commande")
    eoq = models.PositiveIntegerField("quantité économique")
    suggested_qty = models.PositiveIntegerField("quantité suggérée")
    suggested_date = models.DateField("date de commande suggérée")
    priority = models.CharField("priorité", max_length=6, choices=Priority.choices)
    estimated_cost = models.DecimalField("coût estimé", max_digits=12, decimal_places=2)
    within_budget = models.BooleanField("dans le budget", null=True, blank=True)
    budget_note = models.TextField("note budgétaire", blank=True, default="")
    simulation = models.JSONField("simulation", default=dict, blank=True)
    rationale = models.TextField("justification")
    status = models.CharField(
        "état",
        max_length=10,
        choices=RecommendationStatus.choices,
        default=RecommendationStatus.OPEN,
    )
    decided_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="recommendation_decisions",
    )
    decided_at = models.DateTimeField("décision", null=True, blank=True)
    dismiss_reason = models.TextField("motif", blank=True, default="")
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        verbose_name = "recommandation"
        verbose_name_plural = "recommandations"
        constraints = [
            models.UniqueConstraint(
                fields=["run", "product"], name="recommendation_run_product_unique"
            ),
            models.CheckConstraint(
                condition=Q(avg_daily_demand__gte=0) & Q(demand_std_daily__gte=0),
                name="recommendation_demand_gte_0",
            ),
            models.CheckConstraint(
                condition=Q(lead_time_mean_days__gt=0) & Q(lead_time_std_days__gte=0),
                name="recommendation_lead_time_valid",
            ),
            models.CheckConstraint(
                condition=Q(service_level__gte=0.5) & Q(service_level__lte=0.999),
                name="recommendation_service_level_range",
            ),
            models.CheckConstraint(
                condition=Q(estimated_cost__gte=0), name="recommendation_cost_gte_0"
            ),
            models.CheckConstraint(
                condition=Q(priority__in=Priority.values), name="recommendation_priority_valid"
            ),
            models.CheckConstraint(
                condition=Q(status__in=RecommendationStatus.values),
                name="recommendation_status_valid",
            ),
            models.CheckConstraint(
                condition=Q(status=RecommendationStatus.OPEN) | Q(decided_at__isnull=False),
                name="recommendation_decision_consistent",
            ),
        ]
        indexes = [models.Index(fields=["status", "priority"], name="reco_status_priority_ix")]

    def __str__(self) -> str:
        return f"Recommandation · {self.product}"


class AnomalyKind(models.TextChoices):
    LARGE_OUT = "LARGE_OUT", "Sortie anormalement élevée"
    BURST = "BURST", "Rafale de mouvements"
    SUDDEN_VARIATION = "SUDDEN_VARIATION", "Variation soudaine"
    STOCK_INCONSISTENCY = "STOCK_INCONSISTENCY", "Stock incohérent"
    LARGE_ADJUSTMENT = "LARGE_ADJUSTMENT", "Ajustement important"
    FREQUENT_ADJUSTMENTS = "FREQUENT_ADJUSTMENTS", "Ajustements répétés"
    LOSS_SPIKE = "LOSS_SPIKE", "Pic de pertes"
    OFF_HOURS = "OFF_HOURS", "Hors jours ou heures ouvrés"
    ML_OUTLIER = "ML_OUTLIER", "Comportement inhabituel"


class RiskLevel(models.TextChoices):
    LOW = "LOW", "Faible"
    MEDIUM = "MEDIUM", "Moyen"
    HIGH = "HIGH", "Élevé"


class AnomalyStatus(models.TextChoices):
    NEW = "NEW", "Nouvelle"
    CONFIRMED = "CONFIRMED", "Confirmée"
    JUSTIFIED = "JUSTIFIED", "Justifiée"
    FALSE_POSITIVE = "FALSE_POSITIVE", "Fausse alerte"


#: Reviews that say the movements were normal: kept out of ML training, never re-flagged
#: for the same reason.
CLEARED_STATUSES = (AnomalyStatus.JUSTIFIED, AnomalyStatus.FALSE_POSITIVE)


class Anomaly(models.Model):
    """A suspicious movement (or group of movements) found by a detection run, its
    ensemble score and explanation, and the review by a user."""

    run = models.ForeignKey(AnalyticsRun, on_delete=models.CASCADE, related_name="anomalies")
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="anomalies")
    movement = models.ForeignKey(
        "inventory.StockMovement",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="anomalies",
        verbose_name="mouvement principal",
    )
    related_movements = models.ManyToManyField(
        "inventory.StockMovement",
        blank=True,
        related_name="related_anomalies",
        verbose_name="mouvements concernés",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="anomalies",
        verbose_name="utilisateur",
    )
    kind = models.CharField("type", max_length=25, choices=AnomalyKind.choices)
    score = models.DecimalField("score", max_digits=5, decimal_places=4)
    risk_level = models.CharField("risque", max_length=6, choices=RiskLevel.choices)
    explanation = models.TextField("explication")
    contributing_factors = models.JSONField("facteurs", default=list, blank=True)
    fingerprint = models.CharField("empreinte", max_length=64)
    occurred_at = models.DateTimeField("survenue")
    status = models.CharField(
        "état", max_length=15, choices=AnomalyStatus.choices, default=AnomalyStatus.NEW
    )
    review_comment = models.TextField("commentaire", blank=True, default="")
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="anomaly_reviews",
        verbose_name="vérifiée par",
    )
    reviewed_at = models.DateTimeField("vérification", null=True, blank=True)
    detected_at = models.DateTimeField("détection", default=timezone.now)

    class Meta:
        verbose_name = "anomalie"
        verbose_name_plural = "anomalies"
        constraints = [
            models.UniqueConstraint(fields=["fingerprint"], name="anomaly_fingerprint_unique"),
            models.CheckConstraint(
                condition=Q(kind__in=AnomalyKind.values), name="anomaly_kind_valid"
            ),
            models.CheckConstraint(
                condition=Q(score__gte=0) & Q(score__lte=1), name="anomaly_score_range"
            ),
            models.CheckConstraint(
                condition=Q(risk_level__in=RiskLevel.values), name="anomaly_risk_valid"
            ),
            models.CheckConstraint(
                condition=Q(status__in=AnomalyStatus.values), name="anomaly_status_valid"
            ),
            models.CheckConstraint(
                condition=Q(status=AnomalyStatus.NEW) | Q(reviewed_at__isnull=False),
                name="anomaly_review_consistent",
            ),
            models.CheckConstraint(
                condition=~Q(status__in=CLEARED_STATUSES) | ~Q(review_comment=""),
                name="anomaly_justification_comment",
            ),
        ]
        indexes = [
            models.Index(
                fields=["status", "risk_level", "occurred_at"],
                name="anomaly_status_risk_ix",
            ),
            models.Index(fields=["product", "occurred_at"], name="anomaly_product_occurred_ix"),
        ]

    def __str__(self) -> str:
        return f"Anomalie · {self.get_kind_display()} · {self.product}"  # pyright: ignore[reportAttributeAccessIssue]
