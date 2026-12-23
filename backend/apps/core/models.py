"""Shared models: the append-only audit log and the system settings singleton.

Both follow ``docs/database/erd.md`` § 2.13 and § 2.14 column by column.
"""

from __future__ import annotations

from datetime import time
from decimal import Decimal
from typing import Any, ClassVar

from django.conf import settings
from django.contrib.postgres.fields import ArrayField
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.db.models import F, Q


class AuditAction(models.TextChoices):
    CREATE = "CREATE", "Création"
    UPDATE = "UPDATE", "Modification"
    ARCHIVE = "ARCHIVE", "Archivage"
    DELETE = "DELETE", "Suppression"
    LOGIN = "LOGIN", "Connexion"
    LOGIN_FAILED = "LOGIN_FAILED", "Échec de connexion"
    LOGOUT = "LOGOUT", "Déconnexion"
    PASSWORD_CHANGE = "PASSWORD_CHANGE", "Changement de mot de passe"
    STOCK_MOVEMENT = "STOCK_MOVEMENT", "Mouvement de stock"
    PO_RECEIVE = "PO_RECEIVE", "Réception de commande"
    PO_CANCEL = "PO_CANCEL", "Annulation de commande"
    RECOMMENDATION_ORDER = "RECOMMENDATION_ORDER", "Commande depuis une recommandation"
    RECOMMENDATION_DISMISS = "RECOMMENDATION_DISMISS", "Recommandation ignorée"
    ANOMALY_REVIEW = "ANOMALY_REVIEW", "Vérification d'anomalie"
    ALERT_RESOLVE = "ALERT_RESOLVE", "Clôture d'alerte"
    ANALYTICS_RUN = "ANALYTICS_RUN", "Analyse lancée"
    SETTINGS_CHANGE = "SETTINGS_CHANGE", "Changement de paramètres"


class AuditLog(models.Model):
    """Append-only trace of every write (cahier §7 « Traçabilité »).

    A PostgreSQL trigger (``auditlog_immutable``) refuses UPDATE and DELETE, so the actor
    is ``PROTECT``: a user who appears here is deactivated, never deleted.
    Entries are written by ``apps.core.services.record_audit`` only.
    """

    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="auteur",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="audit_entries",
    )
    action = models.CharField("action", max_length=30, choices=AuditAction.choices)
    target_type = models.CharField("type de l'objet", max_length=50, blank=True)
    target_id = models.BigIntegerField("identifiant de l'objet", null=True, blank=True)
    target_repr = models.CharField("objet", max_length=255, blank=True)
    changes = models.JSONField("changements", default=dict, blank=True)
    ip = models.GenericIPAddressField("adresse IP", null=True, blank=True)
    created_at = models.DateTimeField("date", auto_now_add=True)

    class Meta:
        verbose_name = "entrée du journal"
        verbose_name_plural = "journal d'audit"
        ordering = ["-created_at", "-id"]
        constraints = [
            models.CheckConstraint(
                condition=Q(action__in=AuditAction.values), name="audit_action_valid"
            ),
        ]
        indexes = [
            models.Index(fields=["created_at"], name="audit_created_ix"),
            models.Index(fields=["actor", "created_at"], name="audit_actor_created_ix"),
            models.Index(fields=["action", "created_at"], name="audit_action_created_ix"),
            models.Index(fields=["target_type", "target_id"], name="audit_target_ix"),
        ]

    def __str__(self) -> str:
        return f"{AuditAction(self.action).label} — {self.target_repr or self.target_type}"


def _default_working_days() -> list[int]:
    return [1, 2, 3, 4, 5]


class SystemSettings(models.Model):
    """The single row of business settings (``id = 1``), read with ``SystemSettings.load()``."""

    SINGLETON_ID = 1

    id = models.PositiveSmallIntegerField(primary_key=True, default=SINGLETON_ID, editable=False)
    company_name = models.CharField("nom de l'entreprise", max_length=150, default="SmartStock")
    currency = models.CharField("devise", max_length=3, default="MRU")

    abc_threshold_a = models.DecimalField(
        "seuil classe A", max_digits=4, decimal_places=3, default=Decimal("0.800")
    )
    abc_threshold_b = models.DecimalField(
        "seuil classe B", max_digits=4, decimal_places=3, default=Decimal("0.950")
    )
    xyz_threshold_x = models.DecimalField(
        "seuil classe X", max_digits=4, decimal_places=2, default=Decimal("0.50")
    )
    xyz_threshold_y = models.DecimalField(
        "seuil classe Y", max_digits=4, decimal_places=2, default=Decimal("1.00")
    )
    classification_months = models.PositiveSmallIntegerField(
        "période de classification (mois)",
        default=12,
        validators=[MinValueValidator(3), MaxValueValidator(36)],
    )

    service_level_a = models.DecimalField(
        "taux de service classe A", max_digits=4, decimal_places=3, default=Decimal("0.980")
    )
    service_level_b = models.DecimalField(
        "taux de service classe B", max_digits=4, decimal_places=3, default=Decimal("0.950")
    )
    service_level_c = models.DecimalField(
        "taux de service classe C", max_digits=4, decimal_places=3, default=Decimal("0.900")
    )
    ordering_cost = models.DecimalField(
        "coût de passation", max_digits=12, decimal_places=2, default=Decimal("500.00")
    )
    holding_cost_rate = models.DecimalField(
        "taux de possession", max_digits=4, decimal_places=3, default=Decimal("0.200")
    )
    purchase_budget = models.DecimalField(
        "budget d'achat", max_digits=12, decimal_places=2, null=True, blank=True
    )

    forecast_horizon_weeks = models.PositiveSmallIntegerField(
        "horizon de prévision (semaines)",
        default=4,
        validators=[MinValueValidator(1), MaxValueValidator(12)],
    )
    simulation_months = models.PositiveSmallIntegerField(
        "période de simulation (mois)",
        default=6,
        validators=[MinValueValidator(1), MaxValueValidator(18)],
    )

    anomaly_zscore_threshold = models.DecimalField(
        "seuil du z-score", max_digits=4, decimal_places=2, default=Decimal("3.50")
    )
    anomaly_burst_count = models.PositiveSmallIntegerField(
        "mouvements d'une rafale", default=5, validators=[MinValueValidator(2)]
    )
    anomaly_burst_window_minutes = models.PositiveSmallIntegerField(
        "fenêtre d'une rafale (minutes)", default=60, validators=[MinValueValidator(1)]
    )
    working_days = ArrayField(
        models.PositiveSmallIntegerField(),
        verbose_name="jours ouvrés",
        default=_default_working_days,
        help_text="ISO 8601 : 1 = lundi … 7 = dimanche.",
    )
    working_hours_start = models.TimeField("début des heures ouvrées", default=time(8, 0))
    working_hours_end = models.TimeField("fin des heures ouvrées", default=time(18, 0))
    anomaly_medium_threshold = models.DecimalField(
        "seuil de risque moyen", max_digits=4, decimal_places=3, default=Decimal("0.400")
    )
    anomaly_high_threshold = models.DecimalField(
        "seuil de risque élevé", max_digits=4, decimal_places=3, default=Decimal("0.700")
    )
    ensemble_weight_rules = models.DecimalField(
        "poids des règles", max_digits=4, decimal_places=3, default=Decimal("0.500")
    )
    ensemble_weight_iforest = models.DecimalField(
        "poids d'IsolationForest", max_digits=4, decimal_places=3, default=Decimal("0.300")
    )
    ensemble_weight_lof = models.DecimalField(
        "poids de LocalOutlierFactor", max_digits=4, decimal_places=3, default=Decimal("0.200")
    )
    iforest_contamination = models.DecimalField(
        "contamination d'IsolationForest", max_digits=4, decimal_places=3, default=Decimal("0.020")
    )
    nightly_analytics_enabled = models.BooleanField("analyse nocturne", default=True)

    updated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        verbose_name="modifié par",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )
    updated_at = models.DateTimeField("dernière modification", auto_now=True)

    objects: ClassVar[models.Manager[SystemSettings]]

    class Meta:
        verbose_name = "paramètres du système"
        verbose_name_plural = "paramètres du système"
        constraints = [
            models.CheckConstraint(condition=Q(id=1), name="settings_singleton"),
            models.CheckConstraint(
                condition=Q(abc_threshold_a__gt=0)
                & Q(abc_threshold_a__lt=F("abc_threshold_b"))
                & Q(abc_threshold_b__lt=1),
                name="settings_abc_thresholds_valid",
            ),
            models.CheckConstraint(
                condition=Q(xyz_threshold_x__gt=0) & Q(xyz_threshold_x__lt=F("xyz_threshold_y")),
                name="settings_xyz_thresholds_valid",
            ),
            models.CheckConstraint(
                condition=Q(classification_months__gte=3) & Q(classification_months__lte=36),
                name="settings_classification_months_range",
            ),
            models.CheckConstraint(
                condition=Q(service_level_a__gte=Decimal("0.5"))
                & Q(service_level_a__lte=Decimal("0.999"))
                & Q(service_level_b__gte=Decimal("0.5"))
                & Q(service_level_b__lte=Decimal("0.999"))
                & Q(service_level_c__gte=Decimal("0.5"))
                & Q(service_level_c__lte=Decimal("0.999")),
                name="settings_service_levels_range",
            ),
            models.CheckConstraint(
                condition=Q(ordering_cost__gte=0), name="settings_ordering_cost_gte_0"
            ),
            models.CheckConstraint(
                condition=Q(holding_cost_rate__gt=0) & Q(holding_cost_rate__lte=1),
                name="settings_holding_cost_rate_range",
            ),
            models.CheckConstraint(
                condition=Q(purchase_budget__isnull=True) | Q(purchase_budget__gt=0),
                name="settings_purchase_budget_gt_0",
            ),
            models.CheckConstraint(
                condition=Q(forecast_horizon_weeks__gte=1) & Q(forecast_horizon_weeks__lte=12),
                name="settings_forecast_horizon_range",
            ),
            models.CheckConstraint(
                condition=Q(simulation_months__gte=1) & Q(simulation_months__lte=18),
                name="settings_simulation_months_range",
            ),
            models.CheckConstraint(
                condition=Q(anomaly_zscore_threshold__gt=0), name="settings_zscore_gt_0"
            ),
            models.CheckConstraint(
                condition=Q(anomaly_burst_count__gte=2), name="settings_burst_count_gte_2"
            ),
            models.CheckConstraint(
                condition=Q(anomaly_burst_window_minutes__gte=1),
                name="settings_burst_window_gte_1",
            ),
            models.CheckConstraint(
                # Not empty, and every value is an ISO weekday (1..7).
                condition=Q(working_days__len__gte=1)
                & Q(working_days__contained_by=[1, 2, 3, 4, 5, 6, 7]),
                name="settings_working_days_valid",
            ),
            models.CheckConstraint(
                condition=Q(working_hours_start__lt=F("working_hours_end")),
                name="settings_working_hours_valid",
            ),
            models.CheckConstraint(
                condition=Q(anomaly_medium_threshold__gt=0)
                & Q(anomaly_medium_threshold__lt=F("anomaly_high_threshold"))
                & Q(anomaly_high_threshold__lte=1),
                name="settings_risk_thresholds_valid",
            ),
            models.CheckConstraint(
                condition=Q(
                    ensemble_weight_rules=Decimal(1)
                    - F("ensemble_weight_iforest")
                    - F("ensemble_weight_lof")
                ),
                name="settings_ensemble_weights_sum_1",
            ),
            models.CheckConstraint(
                condition=Q(iforest_contamination__gt=0)
                & Q(iforest_contamination__lte=Decimal("0.5")),
                name="settings_contamination_range",
            ),
        ]

    def __str__(self) -> str:
        return "Paramètres du système"

    def save(self, *args: Any, **kwargs: Any) -> None:
        self.pk = self.SINGLETON_ID
        super().save(*args, **kwargs)

    @classmethod
    def load(cls) -> SystemSettings:
        """The settings row (created by a migration; recreated with defaults if missing)."""
        instance, _ = cls.objects.get_or_create(pk=cls.SINGLETON_ID)
        return instance
