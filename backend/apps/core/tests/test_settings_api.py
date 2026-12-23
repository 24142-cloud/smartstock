"""``settings/`` (administrators) and ``settings/public/`` (every role)."""

from decimal import Decimal

import pytest
from django.db import IntegrityError, transaction
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.core.models import AuditAction, AuditLog, SystemSettings

pytestmark = pytest.mark.django_db

SETTINGS = "/api/v1/settings/"
PUBLIC = "/api/v1/settings/public/"


def test_the_migration_creates_the_row_with_erd_defaults() -> None:
    current = SystemSettings.load()

    assert current.pk == 1
    assert current.currency == "MRU"
    assert current.abc_threshold_a == Decimal("0.800")
    assert current.working_days == [1, 2, 3, 4, 5]
    assert str(current.working_hours_start) == "08:00:00"


def test_a_second_row_is_refused() -> None:
    with pytest.raises(IntegrityError), transaction.atomic():
        SystemSettings.objects.bulk_create([SystemSettings(id=2)])


def test_database_checks_cross_field_rules() -> None:
    with pytest.raises(IntegrityError), transaction.atomic():
        SystemSettings.objects.filter(pk=1).update(abc_threshold_a=Decimal("0.960"))
    with pytest.raises(IntegrityError), transaction.atomic():
        SystemSettings.objects.filter(pk=1).update(ensemble_weight_lof=Decimal("0.300"))
    with pytest.raises(IntegrityError), transaction.atomic():
        SystemSettings.objects.filter(pk=1).update(working_days=[])


def test_public_settings_for_every_role(api_client: APIClient, manager_user: User) -> None:
    api_client.force_authenticate(manager_user)

    response = api_client.get(PUBLIC)

    assert response.status_code == 200
    assert response.json() == {
        "company_name": "SmartStock",
        "currency": "MRU",
        "timezone": "Africa/Nouakchott",
        "forecast_horizon_weeks": 4,
        "working_days": [1, 2, 3, 4, 5],
        "working_hours_start": "08:00:00",
        "working_hours_end": "18:00:00",
    }


def test_admin_reads_every_setting(api_client: APIClient, admin_user: User) -> None:
    api_client.force_authenticate(admin_user)

    body = api_client.get(SETTINGS).json()

    assert body["iforest_contamination"] == "0.020"
    assert body["purchase_budget"] is None
    assert "id" not in body


def test_admin_updates_settings_and_audit_logged(api_client: APIClient, admin_user: User) -> None:
    api_client.force_authenticate(admin_user)

    response = api_client.patch(
        SETTINGS, {"company_name": "Quincaillerie du Ksar", "working_days": [6, 1, 2, 2]}
    )

    assert response.status_code == 200
    assert response.json()["working_days"] == [1, 2, 6]
    assert response.json()["updated_by"] == admin_user.pk
    entry = AuditLog.objects.get(action=AuditAction.SETTINGS_CHANGE)
    assert entry.changes["company_name"] == ["SmartStock", "Quincaillerie du Ksar"]


def test_patch_without_change_writes_no_audit(api_client: APIClient, admin_user: User) -> None:
    api_client.force_authenticate(admin_user)

    api_client.patch(SETTINGS, {"currency": "MRU"})

    assert not AuditLog.objects.exists()


@pytest.mark.parametrize(
    ("payload", "field"),
    [
        ({"abc_threshold_a": "0.960"}, "abc_threshold_a"),
        ({"abc_threshold_b": "0.700"}, "abc_threshold_b"),
        ({"xyz_threshold_y": "0.40"}, "xyz_threshold_y"),
        ({"working_hours_end": "07:00"}, "working_hours_end"),
        ({"anomaly_high_threshold": "0.300"}, "anomaly_high_threshold"),
        ({"ensemble_weight_lof": "0.300"}, "ensemble_weight_lof"),
        ({"service_level_a": "0.400"}, "service_level_a"),
        ({"iforest_contamination": "0.600"}, "iforest_contamination"),
        ({"holding_cost_rate": "0"}, "holding_cost_rate"),
        ({"working_days": []}, "working_days"),
        ({"working_days": [0, 8]}, "working_days"),
        ({"classification_months": 40}, "classification_months"),
        ({"purchase_budget": "0"}, "purchase_budget"),
    ],
)
def test_cross_field_validation(
    api_client: APIClient, admin_user: User, payload: dict[str, object], field: str
) -> None:
    api_client.force_authenticate(admin_user)

    response = api_client.patch(SETTINGS, payload, format="json")

    assert response.status_code == 400
    assert field in response.json()["errors"]


def test_weights_may_change_together(api_client: APIClient, admin_user: User) -> None:
    api_client.force_authenticate(admin_user)

    response = api_client.patch(
        SETTINGS,
        {
            "ensemble_weight_rules": "0.400",
            "ensemble_weight_iforest": "0.400",
            "ensemble_weight_lof": "0.200",
        },
    )

    assert response.status_code == 200


def test_manager_forbidden(api_client: APIClient, manager_user: User) -> None:
    api_client.force_authenticate(manager_user)

    read = api_client.get(SETTINGS)
    write = api_client.patch(SETTINGS, {"currency": "EUR"})

    assert read.status_code == write.status_code == 403
    assert write.json()["detail"] == "Vous n'avez pas les droits nécessaires pour cette action."
    assert SystemSettings.load().currency == "MRU"
