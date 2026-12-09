"""Provide an isolated app and reusable report payload for API tests."""
from secrets import token_urlsafe

import pytest
from fastapi.testclient import TestClient

from app import database as db, panel_auth
from app.main import app


@pytest.fixture
def client(tmp_path, monkeypatch):
    # Application lifespan creates a fresh SQLite file per API test.
    monkeypatch.setenv("CAMPUSFIX_DB", str(tmp_path / "test.db"))
    with TestClient(app, base_url="https://testserver") as session:
        yield session


@pytest.fixture
def administrator(client):
    value = {"email": "workflow@campus.test", "passphrase": token_urlsafe(24)}
    with db.connection(app.state.db, write=True) as conn:
        panel_auth.create_user(conn, panel_auth.AdminSetup(
            name="Workflow Administrator", identifier="workflow-admin", **value), "admin")
    assert client.post("/api/account/login", json=value).status_code == 200
    return client


@pytest.fixture
def payload():
    # Tests can override individual fields while exercising the normal endpoint.
    return {
        "title": "WiFi fails in lab",
        "description": "The network drops halfway through practical sessions.",
        "building": "Academic Block",
    }
