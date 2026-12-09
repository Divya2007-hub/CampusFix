"""Verify the two panels, complaint lifecycle and access boundaries."""
import base64
from secrets import token_urlsafe
import sqlite3
import struct
import zlib

from fastapi.testclient import TestClient
import pytest

from app import database as db, panel_auth, panel_setup
from app.main import app
from app.panel_db import migrate


@pytest.fixture
def portal(tmp_path, monkeypatch):
    monkeypatch.setenv("CAMPUSFIX_DB", str(tmp_path / "portal.db"))
    with TestClient(app, base_url="https://testserver") as browser:
        credentials = {"email": "admin@campus.test", "passphrase": token_urlsafe(24)}
        with db.connection(app.state.db, write=True) as conn:
            panel_auth.create_user(conn, panel_auth.AdminSetup(
                name="Test Administrator", identifier="test-admin", **credentials), "admin")
        yield browser, credentials


def sign_in(browser, fields):
    result = browser.post("/api/account/login", json=fields)
    assert result.status_code == 200, result.text
    return result.json()


def register(browser, role="student", identity="student-test", department=None):
    # Assignment in these tests still uses a complaint-routing department.
    routing = browser.get("/api/account/departments").json()[0]["id"]
    chosen = department or browser.get(
        "/api/account/registration-departments", params={"role": role},
    ).json()["departments"][0]
    credentials = {"email": identity + "@campus.test", "passphrase": token_urlsafe(24)}
    payload = dict(credentials, name="Test Reporter", role=role, department=chosen,
                   identifier=identity)
    result = browser.post("/api/account/register", json=payload)
    assert result.status_code == 201, result.text
    assert result.json()["department"] == chosen
    return credentials, routing


def submit(browser, **options):
    item = dict(title="Broken classroom fan", description="The classroom fan is not spinning.",
                building="Academic Block", category="Electrical", urgency="MEDIUM",
                location="North wing", room="Room 2")
    result = browser.post("/api/panel/cases", json=item | options)
    assert result.status_code == 201, result.text
    return result.json()["tracking_id"]


def act(browser, code, action, **fields):
    return browser.post(f"/api/panel/cases/{code}/admin", json=dict(fields, action=action))


def reply(browser, code, action, **fields):
    return browser.post(f"/api/panel/cases/{code}/reply", json=dict(fields, action=action))


def sample_png():
    # Construct a tiny, valid JPEG-independent photo to exercise the PNG validator.
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    header = struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)
    data = bytes.fromhex("89504e470d0a1a0a") + chunk(b"IHDR", header)
    data += chunk(b"IDAT", zlib.compress(bytes([0, 12, 40, 77]))) + chunk(b"IEND", b"")
    return base64.b64encode(data).decode()


def test_end_to_end_review_evidence_confirmation_and_metrics(portal):
    browser, administrator = portal
    student, department = register(browser)
    code = submit(browser, photo=sample_png())
    detail = f"/api/panel/cases/{code}"
    assert browser.get(detail).json()["state"] == "Submitted"
    assert browser.get("/api/panel/profile/stats").json()["personal"][0]["count"] == 1
    assert browser.get("/admin", follow_redirects=False).headers["location"] == "/panel"
    assert act(browser, code, "review").status_code == 403
    sign_in(browser, administrator)
    assert browser.get("/admin").status_code == 200
    assert browser.get("/api/panel/notices").json()["items"][0]["code"] == code
    assert act(browser, code, "fix").status_code == 409
    assert act(browser, code, "review", note="Checked the classroom report.").status_code == 200
    assert act(browser, code, "assign", department_id=department).status_code == 200
    assert act(browser, code, "begin").status_code == 200
    assert act(browser, code, "fix", photo=sample_png()).status_code == 200
    assert browser.get(detail).json()["reporters"][0]["email"] == student["email"]
    assert browser.get("/api/panel/admin/stats").json()["rate"] == 0
    sign_in(browser, student)
    record = browser.get(detail).json()
    assert record["can_confirm"] and "reporters" not in record
    image_id = next(photo["id"] for photo in record["files"] if photo["kind"] == "repair")
    assert browser.get(f"{detail}/photos/{image_id}").headers["content-type"] == "image/png"
    notice = browser.get("/api/panel/notices").json()
    assert any("confirm" in row["message"] for row in notice["items"])
    assert browser.post(f"/api/panel/notices/{notice['items'][0]['id']}/read").status_code == 200
    assert reply(browser, code, "confirm").json()["state"] == "Closed"
    assert browser.get(f"/api/complaints/{code}").json()["status"] == "Resolved"
    sign_in(browser, administrator)
    assert browser.get("/api/panel/admin/stats").json()["rate"] == 100
    assert browser.get(detail).json()["events"][-1]["actor"] == "Test Reporter"


def test_reopen_and_close_requires_valid_transition_and_reason(portal):
    browser, administrator = portal
    student, dept = register(browser)
    code = submit(browser)
    sign_in(browser, administrator)
    steps = [("review", {}), ("assign", {"department_id": dept}), ("begin", {}), ("fix", {})]
    for action, fields in steps:
        assert act(browser, code, action, **fields).status_code == 200
    assert act(browser, code, "close").status_code == 422
    sign_in(browser, student)
    assert reply(browser, code, "dispute").status_code == 422
    assert reply(browser, code, "dispute", note="The fan still does not turn.").json()[
        "state"
    ] == "Reopened"
    sign_in(browser, administrator)
    notices = browser.get("/api/panel/notices").json()["items"]
    assert any("reopened" in row["message"] for row in notices)
    assert act(browser, code, "begin").status_code == 409
    assert act(browser, code, "review").json()["state"] == "Under Review"


def test_registration_scope_and_private_evidence(portal):
    browser, administrator = portal
    reporter, department = register(browser, "staff", "staff-test")
    code = submit(browser, anonymous=True, photo=sample_png())
    assert "Test Reporter" not in browser.get(f"/api/complaints/{code}").text
    path = f"/api/panel/cases/{code}"
    image = browser.get(path).json()["files"][0]["id"]
    photo_url = f"{path}/photos/{image}"
    assert browser.get(photo_url).status_code == 200
    register(browser, identity="another-student")
    assert browser.get(path).status_code == browser.get(photo_url).status_code == 404
    assert browser.get("/api/panel/cases?scope=admin").status_code == 403
    assert reply(browser, code, "information", note="Unauthorized.").status_code == 404
    assert browser.post("/api/account/register", json={
        "email": "other@campus.test", "passphrase": token_urlsafe(24), "identifier": "bad-admin",
        "name": "Unauthorized", "role": "admin", "department": "Other",
    }).status_code == 422
    sign_in(browser, reporter)
    assert browser.get("/api/panel/admin/users").status_code == 403
    sign_in(browser, administrator)
    assert browser.get(photo_url).status_code == 200


def test_admin_registration_uses_one_time_environment_code(client, monkeypatch):
    access_code = token_urlsafe(32)
    passphrase = token_urlsafe(24)
    monkeypatch.setenv("CAMPUSFIX_ADMIN_CODE", access_code)
    response = client.post("/api/account/register", json={
        "email": "first-admin@campus.test", "passphrase": passphrase,
        "identifier": "first-admin", "name": "First Administrator", "role": "admin",
        "admin_access_code": access_code,
    })
    assert response.status_code == 201, response.text
    assert response.json()["role"] == "admin"
    assert client.get("/admin").status_code == 200
    assert client.get("/panel", follow_redirects=False).headers["location"] == "/admin"
    with db.connection(app.state.db) as conn:
        user = conn.execute(
            "SELECT salt, digest FROM users WHERE email = ?", ("first-admin@campus.test",)
        ).fetchone()
        assert user["digest"] == panel_auth.derive(passphrase, user["salt"])
        assert conn.execute(
            "SELECT value FROM panel_settings WHERE name = 'admin_registration_used'"
        ).fetchone()[0] == "1"

    reused = client.post("/api/account/register", json={
        "email": "second-admin@campus.test", "passphrase": token_urlsafe(24),
        "identifier": "second-admin", "name": "Second Administrator", "role": "admin",
        "admin_access_code": access_code,
    })
    assert reused.status_code == 403


def test_admin_registration_rejects_invalid_and_missing_codes(client, monkeypatch):
    monkeypatch.setenv("CAMPUSFIX_ADMIN_CODE", token_urlsafe(32))
    payload = {
        "email": "wrong-admin@campus.test", "passphrase": token_urlsafe(24),
        "identifier": "wrong-admin", "name": "Wrong Administrator", "role": "admin",
        "admin_access_code": token_urlsafe(32),
    }
    assert client.post("/api/account/register", json=payload).status_code == 403
    payload.pop("admin_access_code")
    assert client.post("/api/account/register", json=payload).status_code == 403
    with db.connection(app.state.db) as conn:
        assert conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0


def test_admin_registration_is_disabled_without_configured_code(client, monkeypatch):
    monkeypatch.delenv("CAMPUSFIX_ADMIN_CODE", raising=False)
    response = client.post("/api/account/register", json={
        "email": "disabled-admin@campus.test", "passphrase": token_urlsafe(24),
        "identifier": "disabled-admin", "name": "Disabled Administrator", "role": "admin",
        "admin_access_code": token_urlsafe(32),
    })
    assert response.status_code == 403
    with db.connection(app.state.db) as conn:
        assert conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0


def test_local_setup_cannot_bypass_admin_access_code(client, monkeypatch):
    monkeypatch.setenv("CAMPUSFIX_LOCAL_SETUP", "1")
    monkeypatch.setenv("CAMPUSFIX_ADMIN_CODE", token_urlsafe(32))
    response = client.post("/api/account/setup", json={
        "email": "setup-admin@campus.test", "passphrase": token_urlsafe(24),
        "identifier": "setup-admin", "name": "Setup Administrator",
    })
    assert response.status_code == 403


def test_admin_registration_is_rate_limited(client, monkeypatch):
    monkeypatch.setenv("CAMPUSFIX_ADMIN_CODE", token_urlsafe(32))
    payload = {
        "email": "guess-admin@campus.test", "passphrase": token_urlsafe(24),
        "identifier": "guess-admin", "name": "Guess Administrator", "role": "admin",
        "admin_access_code": token_urlsafe(32),
    }
    for _ in range(10):
        assert client.post("/api/account/register", json=payload).status_code == 403
    assert client.post("/api/account/register", json=payload).status_code == 429


def test_registered_student_cannot_escalate_to_admin(client, monkeypatch):
    monkeypatch.delenv("CAMPUSFIX_ADMIN_CODE", raising=False)
    department = client.get(
        "/api/account/registration-departments", params={"role": "student"},
    ).json()["departments"][0]
    assert client.post("/api/account/register", json={
        "email": "student@campus.test", "passphrase": token_urlsafe(24),
        "identifier": "student-user", "name": "Campus Student", "role": "student",
        "department": department,
    }).status_code == 201
    elevated = client.post("/api/account/register", json={
        "email": "elevated@campus.test", "passphrase": token_urlsafe(24),
        "identifier": "elevated-user", "name": "Campus Student", "role": "admin",
    })
    assert elevated.status_code == 403
    assert client.get("/admin", follow_redirects=False).headers["location"] == "/panel"
    assert client.get("/api/panel/admin/stats").status_code == 403


def test_registration_departments_are_role_specific(portal):
    browser, administrator = portal
    student = browser.get("/api/account/registration-departments?role=student").json()["departments"]
    staff = browser.get("/api/account/registration-departments?role=staff").json()["departments"]
    assert browser.get("/api/account/registration-departments").json() == {
        "student": student, "staff": staff,
    }
    assert len(student) == 14
    assert student[0] == "Computer Science and Engineering (CSE)"
    assert "Civil Maintenance" not in student
    assert student[-1] == "Other"
    assert "Civil Maintenance" in staff
    assert "Computer Science and Engineering (CSE)" in staff
    assert staff.index("Civil Maintenance") > student.index("Computer Science and Engineering (CSE)")
    assert staff[-1] == "Other"

    rejected = browser.post("/api/account/register", json={
        "email": "misplaced@campus.test", "passphrase": token_urlsafe(24),
        "identifier": "misplaced-student", "name": "Misplaced Student", "role": "student",
        "department": "Civil Maintenance",
    })
    assert rejected.status_code == 422

    accepted = browser.post("/api/account/register", json={
        "email": "finance@campus.test", "passphrase": token_urlsafe(24),
        "identifier": "finance-staff", "name": "Finance Staff", "role": "staff",
        "department": "Accounts and Finance",
    })
    assert accepted.status_code == 201
    assert accepted.json()["department"] == "Accounts and Finance"
    with db.connection(app.state.db) as conn:
        stored = conn.execute("SELECT campus_department FROM users WHERE identifier = ?",
                              ("finance-staff",)).fetchone()[0]
    assert stored == "Accounts and Finance"

    sign_in(browser, administrator)
    records = browser.get("/api/panel/admin/users",
                          params={"department": "Accounts and Finance"}).json()["items"]
    assert [row["identifier"] for row in records] == ["finance-staff"]


def test_legacy_accounts_fall_back_to_routing_department(portal):
    browser, _ = portal
    register(browser, identity="legacy-account")
    target = browser.get("/api/account/departments").json()[0]
    with db.connection(app.state.db, write=True) as conn:
        conn.execute(
            "UPDATE users SET campus_department = NULL, department_id = ? WHERE identifier = ?",
            (target["id"], "legacy-account"),
        )
    assert browser.get("/api/account/me").json()["department"] == target["name"]


def test_invalid_photo_cross_origin_and_oversize(portal):
    browser, administrator = portal
    register(browser)
    draft = dict(title="Broken classroom fan", description="The classroom fan is not spinning.",
                 building="Academic Block", category="Electrical", urgency="MEDIUM")
    assert browser.post("/api/panel/cases", json=draft | {"photo": "PHN2Zy8+"}).status_code == 422
    assert browser.post("/api/panel/cases", content=b"a" * 2_900_001).status_code == 413
    code = submit(browser)
    sign_in(browser, administrator)
    result = browser.post(f"/api/panel/cases/{code}/admin", json={"action": "review"},
                          headers={"origin": "https://other.test"})
    assert result.status_code == 403
    assert browser.get(f"/api/panel/cases/{code}").json()["state"] == "Submitted"


def test_admin_management_and_deadline_notification(portal):
    browser, administrator = portal
    student, _ = register(browser)
    code = submit(browser)
    sign_in(browser, administrator)
    department = browser.post("/api/panel/admin/departments", json={
        "name": "Accessibility Services",
    }).json()
    assert browser.patch("/api/panel/admin/departments/" + str(department["id"]),
                         json={"name": "Accessibility Services", "active": False}).status_code == 200
    records = browser.get("/api/panel/admin/users?role=student&q=student").json()["items"]
    assert records[0]["email"] == student["email"] and "digest" not in records[0]
    assert browser.get(f"/api/panel/admin/users/{records[0]['id']}/history").json()["items"]
    assert browser.patch("/api/panel/admin/settings", json={"deadline_days": 4}).status_code == 200
    with db.connection(app.state.db, write=True) as conn:
        conn.execute("UPDATE cases SET deadline='2000-01-01' WHERE code=?", (code,))
    for _ in range(2):
        notice = browser.get("/api/panel/notices").json()["items"]
        assert sum("deadline" in row["message"] for row in notice) == 1
    assert browser.patch(f"/api/panel/admin/users/{records[0]['id']}",
                         json={"active": False}).status_code == 200
    assert browser.post("/api/account/login", json=student).status_code == 401


def test_migration_preserves_existing_public_tracking_id(tmp_path):
    path = tmp_path / "legacy.db"
    db.initialize(path)
    with sqlite3.connect(path) as conn:
        conn.execute(
            """INSERT INTO complaints
               (tracking_id,title,description,building,building_key,anonymous,
                base_score,score,priority,department,status)
               VALUES (?, ?, ?, ?, ?, 1, 15, 15, 'LOW', 'Electrical', 'Resolved')""",
            ("CF-234567", "Old report", "An existing report.", "Library", "library"),
        )
    migrate(path)
    migrate(path)
    with db.connection(path) as conn:
        assert db.lookup(conn, "CF-234567")["title"] == "Old report"
        assert conn.execute("SELECT state FROM cases").fetchone()[0] == "Closed"
        assert conn.execute("SELECT COUNT(*) FROM case_events").fetchone()[0] == 1


def test_optional_demo_is_isolated_and_repeat_safe(tmp_path, monkeypatch):
    path = tmp_path / "sample.db"
    monkeypatch.setenv("CAMPUSFIX_DEMO", "1")
    monkeypatch.setenv("CAMPUSFIX_DB", str(path))
    monkeypatch.setattr(panel_setup, "getpass", lambda prompt: token_urlsafe(24))
    panel_setup.demo()
    with db.connection(path) as conn:
        assert {row[0] for row in conn.execute("SELECT role FROM users")} == {
            "student", "staff", "admin",
        }
        assert {"Submitted", "In Progress", "Fixed", "Closed", "Reopened"} <= {
            row[0] for row in conn.execute("SELECT state FROM cases")
        }
    with pytest.raises(SystemExit, match="new database"):
        panel_setup.demo()
