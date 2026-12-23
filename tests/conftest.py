from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from pulse.app import create_app


@pytest.fixture
def app(tmp_path):
    return create_app(
        database_path=tmp_path / "test-pulse.db",
        api_key="test-secret",
        environment="test",
    )


@pytest.fixture
def client(app):
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def auth_headers():
    return {"X-API-Key": "test-secret"}
