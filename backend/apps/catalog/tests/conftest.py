"""Clients signed in as each role, for the catalog API tests."""

import pytest
from rest_framework.test import APIClient

from apps.accounts.models import User


@pytest.fixture
def admin_client(admin_user: User) -> APIClient:
    client = APIClient()
    client.force_authenticate(admin_user)
    return client


@pytest.fixture
def manager_client(manager_user: User) -> APIClient:
    client = APIClient()
    client.force_authenticate(manager_user)
    return client
