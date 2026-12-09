"""Shared account authentication, session lifecycle and role checks."""
import hashlib
import hmac
import os
import secrets
import time
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, BeforeValidator, ConfigDict, StringConstraints

from . import database as db
from . import departments as catalog
from .panel_db import log
from .validators import clean

api = APIRouter(prefix="/api/account")
COOKIE = "campusfix_account"
LIFETIME = 8 * 3600
# Accounts created before the department split keep their routing department name.
USER_FIELDS = """SELECT u.id, u.name, u.email, u.identifier, u.role, u.active,
       u.department_id, COALESCE(u.campus_department, d.name) AS department
       FROM users u LEFT JOIN departments d ON d.id = u.department_id WHERE u.id = ?"""


def email(value):
    value = clean(value)
    return value.casefold() if isinstance(value, str) else value


Email = Annotated[
    str, StringConstraints(pattern=r"^[^\s@]+@[^\s@]+\.[^\s@]+$", max_length=150),
    BeforeValidator(email),
]
Name = Annotated[str, StringConstraints(min_length=2, max_length=80), BeforeValidator(clean)]
Identifier = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]{1,39}$")]
TextKey = Annotated[str, StringConstraints(min_length=12, max_length=128)]


class Login(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    email: Email
    passphrase: TextKey


class Registration(Login):
    name: Name
    identifier: Identifier
    role: Literal["student", "staff", "admin"]
    department: Annotated[
        str, StringConstraints(min_length=2, max_length=120), BeforeValidator(clean)
    ] | None = None
    admin_access_code: Annotated[str, StringConstraints(min_length=1, max_length=256)] | None = None


class AdminSetup(Login):
    name: Name
    identifier: Identifier
    admin_access_code: Annotated[str, StringConstraints(min_length=1, max_length=256)] | None = None


def form_guard(request):
    local = request.client and request.client.host in {"127.0.0.1", "::1"} and (
        request.url.hostname in {"localhost", "127.0.0.1", "::1"}
    )
    origin = request.headers.get("origin")
    if request.headers.get("sec-fetch-site") == "cross-site" or (
        origin is not None and origin != f"{request.url.scheme}://{request.url.netloc}"
    ):
        raise HTTPException(403, "Open CampusFix on this site")
    if request.url.scheme != "https" and not local:
        raise HTTPException(403, "Account access requires HTTPS")
    return local


def fingerprint(value):
    return hashlib.sha256(value.encode()).digest()


def derive(value, salt):
    return hashlib.pbkdf2_hmac("sha256", value.encode(), salt, 600_000)


def profile(conn, user_id):
    return dict(conn.execute(USER_FIELDS, (user_id,)).fetchone())


def account(conn, request, *, admin=False):
    value = request.cookies.get(COOKIE, "")
    row = None
    if len(value) == 43:
        row = conn.execute(
            """SELECT u.id, u.role FROM panel_sessions s JOIN users u ON u.id = s.user_id
               WHERE s.digest = ? AND s.expires > ? AND u.active = 1""",
            (fingerprint(value), int(time.time())),
        ).fetchone()
    if row is None:
        raise HTTPException(401, "Sign in to continue")
    if admin and row["role"] != "admin":
        raise HTTPException(403, "Administrator access required")
    return row


def revoke(conn, request):
    value = request.cookies.get(COOKIE, "")
    if len(value) == 43:
        conn.execute("DELETE FROM panel_sessions WHERE digest = ?", (fingerprint(value),))


def session(conn, user_id, request, response):
    revoke(conn, request)
    value = secrets.token_urlsafe(32)
    now = int(time.time())
    conn.execute("DELETE FROM panel_sessions WHERE expires <= ?", (now,))
    conn.execute("INSERT INTO panel_sessions VALUES (?, ?, ?)",
                 (fingerprint(value), user_id, now + LIFETIME))
    response.set_cookie(COOKIE, value, max_age=LIFETIME, httponly=True,
                        secure=request.url.scheme == "https", samesite="strict", path="/")


def create_user(conn, body, role, department=None, campus_department=None):
    if conn.execute("SELECT 1 FROM users WHERE email = ? OR identifier = ?",
                    (body.email, body.identifier)).fetchone():
        raise HTTPException(409, "An account already uses that email or campus ID")
    salt = os.urandom(32)
    result = conn.execute(
        """INSERT INTO users(name,email,identifier,department_id,campus_department,role,salt,digest)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (body.name, body.email, body.identifier, department, campus_department, role, salt,
         derive(body.passphrase, salt)),
    )
    log(conn, result.lastrowid, "Account created", role)
    return result.lastrowid


def attempt(conn, peer, now):
    # Persist the login limit across workers instead of tracking it in process memory.
    conn.execute("DELETE FROM login_attempts WHERE window <= ?", (now - 60,))
    row = conn.execute("SELECT attempts FROM login_attempts WHERE peer = ?", (peer,)).fetchone()
    if row and row[0] >= 10:
        return False
    conn.execute(
        """INSERT INTO login_attempts VALUES (?, ?, 1)
           ON CONFLICT(peer) DO UPDATE SET attempts = attempts + 1""", (peer, now),
    )
    return True


def registration_attempt(conn, peer, now):
    conn.execute("DELETE FROM registration_attempts WHERE window <= ?", (now - 60,))
    row = conn.execute(
        "SELECT attempts FROM registration_attempts WHERE peer = ?", (peer,)
    ).fetchone()
    if row and row[0] >= 10:
        return False
    conn.execute(
        """INSERT INTO registration_attempts VALUES (?, ?, 1)
           ON CONFLICT(peer) DO UPDATE SET attempts = attempts + 1""", (peer, now),
    )
    return True


def verify_admin_code(conn, supplied):
    configured = os.environ.get("CAMPUSFIX_ADMIN_CODE")
    if not configured or not supplied or not hmac.compare_digest(
        configured.encode("utf-8"), supplied.encode("utf-8")
    ):
        raise HTTPException(403, "Administrator registration is unavailable or unauthorized")
    used = conn.execute(
        "SELECT 1 FROM panel_settings WHERE name = 'admin_registration_used'"
    ).fetchone()
    admin_exists = conn.execute("SELECT 1 FROM users WHERE role = 'admin'").fetchone()
    if used or admin_exists:
        raise HTTPException(403, "Administrator registration is unavailable or unauthorized")


def consume_admin_code(conn):
    conn.execute(
        "INSERT INTO panel_settings(name, value) VALUES ('admin_registration_used', '1')"
    )


@api.get("/departments")
def departments(request: Request):
    # Complaint routing departments stay separate from registration choices.
    with db.connection(request.app.state.db) as conn:
        return [dict(row) for row in conn.execute(
            "SELECT id, name FROM departments WHERE active = 1 ORDER BY name"
        )]


@api.get("/registration-departments")
def registration_departments(role: Literal["student", "staff"] | None = None):
    if role:
        return {"departments": catalog.for_role(role)}
    return {"student": catalog.for_role("student"), "staff": catalog.for_role("staff")}


@api.post("/register", status_code=201)
def register(body: Registration, request: Request, response: Response):
    form_guard(request)
    peer = request.client.host if request.client else "unknown"
    with db.connection(request.app.state.db, write=True) as conn:
        allowed = registration_attempt(conn, peer, int(time.time()))
    if not allowed:
        raise HTTPException(429, "Too many registration attempts. Try again in a minute.")
    with db.connection(request.app.state.db, write=True) as conn:
        if body.role == "admin":
            if body.department is not None:
                raise HTTPException(422, "Administrators do not select an academic department")
            verify_admin_code(conn, body.admin_access_code)
            identity = create_user(conn, body, "admin")
            consume_admin_code(conn)
        else:
            if body.admin_access_code is not None:
                raise HTTPException(422, "Access codes are only used for administrator accounts")
            if body.department not in catalog.for_role(body.role):
                raise HTTPException(422, "Choose a department available for this account type")
            identity = create_user(conn, body, body.role, campus_department=body.department)
        session(conn, identity, request, response)
        return profile(conn, identity)


@api.post("/login")
def login(body: Login, request: Request, response: Response):
    form_guard(request)
    peer = request.client.host if request.client else "unknown"
    with db.connection(request.app.state.db, write=True) as conn:
        allowed = attempt(conn, peer, int(time.time()))
    if not allowed:
        raise HTTPException(429, "Too many attempts. Try again in a minute.")
    with db.connection(request.app.state.db) as conn:
        user = conn.execute("SELECT id,salt,digest,active FROM users WHERE email = ?",
                            (body.email,)).fetchone()
        actual = derive(body.passphrase, user["salt"] if user else bytes(32))
        valid = hmac.compare_digest(actual, user["digest"] if user else bytes(32))
    if not valid or not user or not user["active"]:
        raise HTTPException(401, "Email or passphrase is incorrect, or the account is inactive")
    with db.connection(request.app.state.db, write=True) as conn:
        if not profile(conn, user["id"])["active"]:
            raise HTTPException(401, "This account is inactive")
        session(conn, user["id"], request, response)
        return profile(conn, user["id"])


@api.post("/logout")
def logout(request: Request, response: Response):
    form_guard(request)
    with db.connection(request.app.state.db, write=True) as conn:
        revoke(conn, request)
    response.delete_cookie(COOKIE, path="/")
    return {"signed_out": True}


@api.get("/me")
def me(request: Request):
    with db.connection(request.app.state.db) as conn:
        return profile(conn, account(conn, request)["id"])


def bootstrap_available(conn, request):
    return (os.environ.get("CAMPUSFIX_LOCAL_SETUP") == "1" and form_guard(request)
            and bool(os.environ.get("CAMPUSFIX_ADMIN_CODE"))
            and not conn.execute(
                "SELECT 1 FROM panel_settings WHERE name = 'admin_registration_used'"
            ).fetchone()
            and not conn.execute("SELECT 1 FROM users WHERE role = 'admin'").fetchone())


@api.get("/setup")
def setup_state(request: Request):
    with db.connection(request.app.state.db) as conn:
        return {"available": bool(bootstrap_available(conn, request))}


@api.post("/setup", status_code=201)
def setup(body: AdminSetup, request: Request, response: Response):
    form_guard(request)
    peer = request.client.host if request.client else "unknown"
    with db.connection(request.app.state.db, write=True) as conn:
        allowed = registration_attempt(conn, peer, int(time.time()))
    if not allowed:
        raise HTTPException(429, "Too many registration attempts. Try again in a minute.")
    with db.connection(request.app.state.db, write=True) as conn:
        if not bootstrap_available(conn, request):
            raise HTTPException(403, "Initial administrator setup is unavailable")
        verify_admin_code(conn, body.admin_access_code)
        identity = create_user(conn, body, "admin")
        consume_admin_code(conn)
        session(conn, identity, request, response)
        return profile(conn, identity)
