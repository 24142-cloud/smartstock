"""API serializers of the dashboard app (``endpoints.md`` § 10)."""

from __future__ import annotations

from rest_framework import serializers

from apps.analytics.serializers import (
    AnomalySerializer,
    ClassificationSerializer,
    RecommendationItemSerializer,
)
from apps.dashboard.selectors import CHART_PERIODS, TO_PROCESS_ITEMS
from apps.inventory.serializers import (
    AlertProductSerializer,
    AlertSerializer,
    MovementSerializer,
    ProductRefSerializer,
    PurchaseOrderSerializer,
)


def money(help_text: str | None = None) -> serializers.DecimalField:
    """An amount in the company currency. These are sums over the whole stock or period:
    no digit limit, so an extreme value can never make the dashboard fail."""
    return serializers.DecimalField(max_digits=None, decimal_places=2, help_text=help_text)


class DashboardKpisSerializer(serializers.Serializer):
    active_products = serializers.IntegerField()
    products_added_this_month = serializers.IntegerField(
        help_text="Produits actifs créés depuis le 1er du mois."
    )
    categories = serializers.IntegerField()
    categories_with_open_alerts = serializers.IntegerField(
        help_text="Catégories actives dont au moins un produit a une alerte ouverte."
    )
    suppliers = serializers.IntegerField()
    open_orders = serializers.IntegerField(
        help_text="Commandes en attente ou partiellement reçues."
    )
    late_orders = serializers.IntegerField(
        help_text="Commandes en cours dont la livraison prévue est passée."
    )
    stock_value = money()
    stock_value_30_days_ago = money(
        help_text="Valeur du stock d'il y a 30 jours, aux prix unitaires actuels."
    )
    out_of_stock = serializers.IntegerField()
    out_of_stock_on_order = serializers.IntegerField(
        help_text="Produits en rupture qui ont une commande en cours."
    )
    low_stock = serializers.IntegerField()
    low_stock_on_order = serializers.IntegerField(
        help_text="Produits en stock faible qui ont une commande en cours."
    )


class OpenAlertsGroupSerializer(serializers.Serializer):
    count = serializers.IntegerField()
    items = AlertSerializer(
        many=True,
        help_text=f"Les {TO_PROCESS_ITEMS} plus urgentes : ruptures d'abord, puis les plus "
        "récentes.",
    )


class DueOrdersGroupSerializer(serializers.Serializer):
    count = serializers.IntegerField()
    items = PurchaseOrderSerializer(
        many=True,
        help_text=f"Les {TO_PROCESS_ITEMS} commandes en cours attendues aujourd'hui ou en "
        "retard, la plus ancienne date prévue d'abord.",
    )


class WatchProductsGroupSerializer(serializers.Serializer):
    count = serializers.IntegerField()
    run_id = serializers.IntegerField(
        allow_null=True, help_text="Classification utilisée (`null` avant la première)."
    )
    items = ClassificationSerializer(
        many=True,
        help_text=f"Les {TO_PROCESS_ITEMS} premiers : changements de classe d'abord, puis les "
        "cellules AY, AZ et BZ par valeur consommée.",
    )


class StockoutRiskSerializer(serializers.Serializer):
    product = ProductRefSerializer()
    quantity = serializers.IntegerField(help_text="Stock actuel.")
    stockout_date = serializers.DateField(help_text="Jour où le stock serait épuisé.")
    days_left = serializers.IntegerField()
    next_delivery_date = serializers.DateField()
    delivery_source = serializers.ChoiceField(
        choices=[("ORDER", "Commande en cours"), ("LEAD_TIME", "Délai d'une commande du jour")]
    )
    order_id = serializers.IntegerField(allow_null=True)
    order_number = serializers.CharField(allow_null=True)
    expected_demand = serializers.DecimalField(
        max_digits=14, decimal_places=2, help_text="Demande prévue jusqu'à la livraison."
    )
    explanation = serializers.CharField()


class StockoutRisksGroupSerializer(serializers.Serializer):
    count = serializers.IntegerField()
    run_id = serializers.IntegerField(
        allow_null=True, help_text="Prévision utilisée (`null` avant la première)."
    )
    items = StockoutRiskSerializer(
        many=True,
        help_text=f"Les {TO_PROCESS_ITEMS} premiers, la rupture la plus proche d'abord.",
    )


class RecommendationsGroupSerializer(serializers.Serializer):
    count = serializers.IntegerField()
    run_id = serializers.IntegerField(
        allow_null=True, help_text="Dernier réapprovisionnement (`null` avant le premier)."
    )
    items = RecommendationItemSerializer(many=True)


class AnomaliesGroupSerializer(serializers.Serializer):
    count = serializers.IntegerField()
    run_id = serializers.IntegerField(
        allow_null=True, help_text="Dernière détection (`null` avant la première)."
    )
    items = AnomalySerializer(many=True)


class ToProcessSerializer(serializers.Serializer):
    open_alerts = OpenAlertsGroupSerializer()
    due_orders = DueOrdersGroupSerializer()
    watch_products = WatchProductsGroupSerializer(
        help_text="Produits à surveiller : forte valeur et demande peu prévisible (AY, AZ, BZ) "
        "ou classe changée à la dernière classification."
    )
    stockout_risks = StockoutRisksGroupSerializer(
        help_text="Produits dont le stock devrait s'épuiser avant la prochaine livraison "
        "(commande en cours, sinon une commande passée aujourd'hui)."
    )
    recommendations = RecommendationsGroupSerializer(
        help_text="Commandes à passer : recommandations à traiter dont la date de commande est "
        "aujourd'hui ou dépassée, par priorité, de la dernière exécution du réapprovisionnement."
    )
    high_risk_anomalies = AnomaliesGroupSerializer(
        help_text="Anomalies à risque élevé encore à vérifier (état « Nouvelle »), les plus "
        "récentes d'abord."
    )


class DashboardForecastSerializer(serializers.Serializer):
    run_id = serializers.IntegerField()
    finished_at = serializers.DateTimeField(allow_null=True)
    weeks = serializers.IntegerField()
    period_start = serializers.DateField()
    period_end = serializers.DateField()
    expected_qty = serializers.DecimalField(max_digits=16, decimal_places=2)
    expected_value = serializers.DecimalField(max_digits=16, decimal_places=2)
    last_weeks_qty = serializers.IntegerField()
    last_weeks_value = serializers.DecimalField(max_digits=16, decimal_places=2)
    change_pct = serializers.DecimalField(max_digits=10, decimal_places=4, allow_null=True)
    accuracy = serializers.DecimalField(max_digits=6, decimal_places=4, allow_null=True)
    naive_accuracy = serializers.DecimalField(max_digits=6, decimal_places=4, allow_null=True)
    stockout_risk_count = serializers.IntegerField()
    explanation = serializers.CharField()


class DashboardSummarySerializer(serializers.Serializer):
    generated_at = serializers.DateTimeField()
    kpis = DashboardKpisSerializer()
    to_process = ToProcessSerializer()
    forecast_summary = DashboardForecastSerializer(
        allow_null=True,
        help_text="Prévisions des 4 prochaines semaines ; `null` avant la première prévision.",
    )
    recent_movements = MovementSerializer(many=True)


class MovementsTotalsSerializer(serializers.Serializer):
    in_qty = serializers.IntegerField()
    out_qty = serializers.IntegerField()
    in_value = money()
    out_value = money()


class MovementsPointSerializer(MovementsTotalsSerializer):
    date = serializers.DateField(help_text="Premier jour du jour, de la semaine ou du mois.")


class MovementsChartSerializer(serializers.Serializer):
    period = serializers.ChoiceField(choices=list(CHART_PERIODS))
    granularity = serializers.ChoiceField(choices=["day", "week", "month"])
    points = MovementsPointSerializer(many=True)
    totals = MovementsTotalsSerializer()
    previous_totals = MovementsTotalsSerializer(
        allow_null=True,
        help_text="Les mêmes totaux sur la période précédente de même durée ; vide quand "
        "l'historique ne la couvre pas entièrement.",
    )


class MovementsChartQuerySerializer(serializers.Serializer):
    period = serializers.ChoiceField(
        choices=list(CHART_PERIODS),
        default="30d",
        error_messages={"invalid_choice": "Période inconnue : 7d, 30d, 90d ou 12m."},
    )


class TopProductSerializer(serializers.Serializer):
    product = AlertProductSerializer()
    demand_qty = serializers.IntegerField()
    demand_value = money(help_text="Demande valorisée au prix unitaire actuel.")
    trend = serializers.ListField(
        child=serializers.IntegerField(),
        help_text="Demande par jour (jusqu'à 31 jours), par semaine (jusqu'à 120 jours) ou "
        "par mois, la plus ancienne d'abord.",
    )


class TopProductsQuerySerializer(serializers.Serializer):
    order = serializers.ChoiceField(choices=["most", "least"], default="most")
    days = serializers.IntegerField(default=30, min_value=1, max_value=365)
    limit = serializers.IntegerField(default=5, min_value=1, max_value=20)
