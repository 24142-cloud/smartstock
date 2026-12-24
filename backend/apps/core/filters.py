"""django-filter filter sets of the core app."""

from __future__ import annotations

import django_filters as filters

from apps.core.models import AuditAction, AuditLog
from apps.inventory.filters import CharInFilter, DateRangeFilterSet, NumberInFilter


class AuditLogFilter(DateRangeFilterSet):
    """``audit-logs/``: author, action, object type and id, period (local days)."""

    actor = NumberInFilter(help_text="Identifiants des auteurs (séparés par des virgules).")
    action = CharInFilter(help_text=f"Actions : {', '.join(AuditAction.values)}.")
    target_type = CharInFilter(
        help_text="Types d'objets (`catalog.product`, `inventory.purchaseorder`…)."
    )
    target_id = filters.NumberFilter(help_text="Identifiant de l'objet.")

    class Meta(DateRangeFilterSet.Meta):
        model = AuditLog
        fields = ["actor", "action", "target_type", "target_id"]
