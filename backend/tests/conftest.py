"""Pytest fixtures: isolated DB + authenticated API client."""
import os
import tempfile

import pytest

# Configure an isolated environment BEFORE importing the app.
_TMP_DB = os.path.join(tempfile.gettempdir(), "algodesk_test.db")
if os.path.exists(_TMP_DB):
    os.remove(_TMP_DB)
os.environ["DATABASE_URL"] = f"sqlite:///{_TMP_DB}"
os.environ["SECRET_KEY"] = "test-secret-key-do-not-use-in-prod"
os.environ["ALLOW_LIVE_TRADING"] = "false"
os.environ["SCHEDULER_ENABLED"] = "false"
# Tests run offline and deterministic — force the synthetic options provider so
# no test reaches out to Yahoo Finance.
os.environ["USE_REAL_DATA"] = "false"
# The whole suite hits auth from one host; keep the per-IP limiter out of the way.
os.environ["AUTH_RATE_LIMIT_PER_MINUTE"] = "100000"

from fastapi.testclient import TestClient  # noqa: E402

from app.database import Base, engine  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def _create_schema():
    Base.metadata.create_all(bind=engine)
    yield
    Base.metadata.drop_all(bind=engine)


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def auth_client(client):
    """A client with a registered + logged-in user; returns (client, headers)."""
    import uuid

    email = f"user_{uuid.uuid4().hex[:8]}@example.com"
    r = client.post(
        "/api/auth/signup",
        json={"name": "Test", "email": email, "password": "secret123"},
    )
    assert r.status_code == 201, r.text
    token = r.json()["access_token"]
    return client, {"Authorization": f"Bearer {token}"}
