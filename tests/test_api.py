"""Cover the public endpoints and verify that private data stays private."""
import sqlite3

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.privacy import hash_contact

# Centralize the public route so helpers exercise the same entry point.
PATH = "/api/complaints"


# Assert creation before any test depends on the returned identifier.
def create(client, payload, **overrides):
    response = client.post(PATH, json=payload | overrides)
    assert response.status_code == 201
    return response.json()


# Apply the protected review sequence before testing public tracking and charts.
def advance(client, code, action, **fields):
    return client.post(f"/api/panel/cases/{code}/admin", json=dict(fields, action=action))


def finish_review(client, code):
    department = client.get("/api/account/departments").json()[0]["id"]
    for action, fields in [
        ("review", {}), ("assign", {"department_id": department}), ("begin", {}),
        ("fix", {}), ("close", {"note": "Repair verified by the administrator."}),
    ]:
        assert advance(client, code, action, **fields).status_code == 200


# The value shown in the receipt must open the corresponding public report.
def test_create_and_public_lookup(client, payload):
    item = create(client, payload)
    assert item["priority"] == "MEDIUM"
    assert item["department"] == "IT"
    assert item["status"] == "Open"
    assert client.get(f"{PATH}/{item['tracking_id']}").json()["title"] == payload["title"]


def test_duplicate_merges_and_boosts(client, payload):
    first = create(client, payload)
    # Building casing can differ without creating a separate complaint.
    for _ in range(4):
        duplicate = client.post(PATH, json=dict(payload, building="academic block"))
        assert duplicate.status_code == 200
    data = duplicate.json()
    assert data["tracking_id"] == first["tracking_id"]
    assert data["affected_students"] == 5
    assert data["priority"] == "HIGH"
    assert data["merged"] is True
    assert len(client.get(PATH).json()) == 1


# A similar issue elsewhere still needs its own route and progress.
def test_different_building_is_distinct(client, payload):
    first = create(client, payload)
    second = create(client, payload, building="Library")
    assert first["tracking_id"] != second["tracking_id"]


# Verify that transitions update chart totals as well as public details.
def test_status_and_dashboard(administrator, payload):
    client = administrator
    code = create(client, payload)["tracking_id"]
    assert advance(client, code, "fix").status_code == 409
    finish_review(client, code)
    public = client.get(f"{PATH}/{code}").json()
    assert public["started_at"] and public["resolved_at"]
    assert advance(client, code, "begin").status_code == 409
    stats = client.get("/api/dashboard").json()
    assert stats["resolution_rate"] == 100
    assert stats["affected_students"] == 1
    assert stats["by_building"] == [{"label": payload["building"], "count": 1}]
    assert stats["by_priority"] == [{"label": "MEDIUM", "count": 1}]
    assert stats["by_department"] == [{"label": "IT", "count": 1}]


def test_resolved_report_can_recur(administrator, payload):
    # A recurrence represents a new incident after the first was resolved.
    code = create(administrator, payload)["tracking_id"]
    finish_review(administrator, code)
    assert create(administrator, payload)["tracking_id"] != code


# Multiple filters intersect and pagination uses the same stable ordering.
def test_combined_filters_and_pagination(client, payload):
    first = create(client, payload)
    second = create(client, payload, building="Library")
    response = client.get(PATH, params={"building": " library ", "priority": "MEDIUM",
                                        "department": "IT", "status": "Open", "limit": 1})
    assert [row["tracking_id"] for row in response.json()] == [second["tracking_id"]]
    all_items = client.get(PATH).json()
    assert {item["tracking_id"] for item in all_items} == {
        first["tracking_id"], second["tracking_id"],
    }
    assert client.get(PATH, params={"limit": 1, "offset": 1}).json() == all_items[1:]


# Malformed identifiers and filter values must fail before any database read.
@pytest.mark.parametrize("url", [
    PATH + "?limit=0", PATH + "?limit=101", PATH + "?offset=-1", PATH + "?priority=URGENT",
    PATH + "?status=Unknown", PATH + "?department=Library", PATH + "?building=%07",
    PATH + "/CF-000000",
])
def test_invalid_query_or_path(client, url):
    response = client.get(url)
    assert response.status_code == 422
    assert response.json()["fields"]


# A well-formed but unused identifier has a distinct missing-resource response.
def test_missing_tracking_id(administrator):
    assert administrator.get(PATH + "/CF-222222").status_code == 404
    assert advance(administrator, "CF-222222", "review").status_code == 404


# Validation feedback never repeats back submitted contact data.
def test_validation_error_does_not_echo_contact(client, payload):
    contact = "student@example.test"
    response = client.post(PATH, json=dict(payload, title="", contact=contact))
    assert response.status_code == 422
    assert contact not in response.text


def test_storage_contains_only_contact_digest(client, payload):
    contact = "student@example.test"
    item = create(client, payload, anonymous=True, contact=contact)
    assert "contact_hash" not in item
    # Inspect the database to verify that public omission is backed by hash storage.
    with sqlite3.connect(app.state.db) as db:
        digest = db.execute("SELECT contact_hash FROM complaints").fetchone()[0]
        salt = db.execute("SELECT value FROM meta WHERE name = ?", ("contact_salt",)).fetchone()[0]
    assert digest == hash_contact(contact, salt)
    assert contact not in digest


# Keep the original description data while restricting how the browser executes content.
def test_html_payload_is_data_and_headers_restrict_scripts(client, payload):
    title = "<img src=x onerror=alert(1)>"
    item = create(client, payload, title=title)
    assert item["title"] == title
    assert client.get(PATH).json()[0]["title"] == title
    page = client.get("/")
    assert "default-src 'self'" in page.headers["Content-Security-Policy"]
    assert page.headers["X-Content-Type-Options"] == "nosniff"
    assert title not in page.text


# A clean installation is ready even when its dashboard has no rows.
def test_health_and_empty_dashboard(client):
    assert client.get("/api/health").json() == {"status": "ok"}
    stats = client.get("/api/dashboard").json()
    assert stats["total"] == stats["resolution_rate"] == 0


def test_only_submitted_reports_persist_across_restart(tmp_path, monkeypatch, payload):
    # A restart retains submitted reports without introducing sample reports.
    monkeypatch.setenv("CAMPUSFIX_DB", str(tmp_path / "restart.db"))
    with TestClient(app) as client:
        assert client.get(PATH).json() == []
        code = create(client, payload)["tracking_id"]
    with TestClient(app) as client:
        assert [item["tracking_id"] for item in client.get(PATH).json()] == [code]
        assert client.get("/api/dashboard").json()["total"] == 1
