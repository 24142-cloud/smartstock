"""Shared pytest fixtures."""

import pytest
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.accounts.tests.factories import UserFactory


@pytest.fixture
def api_client() -> APIClient:
    return APIClient()


@pytest.fixture
def admin_user(db: None) -> User:
    return UserFactory(role=Role.ADMIN)


@pytest.fixture
def manager_user(db: None) -> User:
    return UserFactory(role=Role.MANAGER)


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
